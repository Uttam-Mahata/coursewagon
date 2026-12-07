"""Resolve `diagram://...` placeholders in generated Markdown using Wikimedia Commons SVGs with AI image fallback."""

import logging
import re
from typing import Optional

import requests

from utils.llm_provider import LLMProviderFactory, get_current_llm_provider

logger = logging.getLogger(__name__)

WIKIMEDIA_API_URL = "https://commons.wikimedia.org/w/api.php"
WIKIMEDIA_HEADERS = {
    "User-Agent": "CourseWagon/1.0 (https://coursewagon.gradientgeeks.com; educational diagram fetcher)"
}
DIAGRAM_PATTERN = re.compile(r"!\[([^\]]*)\]\(diagram://([^)\s]+)\)")


def _slugify(text: str, max_len: int = 40) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return (slug[:max_len] or "diagram").strip("-")


def _search_wikimedia_diagram(query: str) -> Optional[tuple[bytes, str, str]]:
    """
    Search Wikimedia Commons for a scientific SVG (or PNG fallback) matching `query`.
    Returns (file_bytes, extension, content_type) or None if nothing suitable is found.
    """
    clean_query = query.replace("-", " ").replace("_", " ").strip()
    if not clean_query:
        return None

    for suffix in ("diagram svg", "svg", "diagram"):
        params = {
            "action": "query",
            "generator": "search",
            "gsrnamespace": "6",  # File: namespace
            "gsrsearch": f"{clean_query} {suffix}",
            "gsrlimit": "5",
            "prop": "imageinfo",
            "iiprop": "url|mime|size",
            "format": "json",
        }
        try:
            resp = requests.get(
                WIKIMEDIA_API_URL,
                params=params,
                headers=WIKIMEDIA_HEADERS,
                timeout=8,
            )
            if resp.status_code != 200:
                continue
            pages = (resp.json().get("query") or {}).get("pages") or {}
            candidates = []
            for page in pages.values():
                info_list = page.get("imageinfo") or []
                if not info_list:
                    continue
                info = info_list[0]
                mime = (info.get("mime") or "").lower()
                url = info.get("url") or ""
                if mime == "image/svg+xml" and url.startswith("https://"):
                    candidates.insert(0, (url, "svg", "image/svg+xml"))
                elif mime == "image/png" and url.startswith("https://"):
                    candidates.append((url, "png", "image/png"))

            for url, ext, mime in candidates:
                dl = requests.get(url, headers=WIKIMEDIA_HEADERS, timeout=10)
                if dl.status_code == 200 and dl.content:
                    return dl.content, ext, mime
        except Exception as e:
            logger.warning(f"Wikimedia diagram lookup failed for '{clean_query}' ({suffix}): {e}")

    return None


def resolve_diagram_placeholders(
    markdown_text: str,
    course_id: int,
    topic_id: int,
    api_key: Optional[str] = None,
    provider_name: Optional[str] = None,
    max_diagrams: int = 3,
) -> str:
    """
    Replace `![alt](diagram://query)` placeholders with OCI-hosted diagram URLs.

    Priority:
    1. Wikimedia Commons SVG/PNG (accurate, free, crisp scientific labels) -> mirrored to OCI
    2. AI raster image via LLMProviderFactory.get_provider(...).generate_image(...) -> uploaded to OCI
    3. Clean text fallback if both fail (never leaves raw `diagram://` links in output)
    """
    if not markdown_text or "diagram://" not in markdown_text:
        return markdown_text

    from utils.unified_storage_helper import storage_helper

    resolved_provider = provider_name or get_current_llm_provider()
    matches = list(DIAGRAM_PATTERN.finditer(markdown_text))
    if not matches:
        return markdown_text

    replacements: list[tuple[tuple[int, int], str]] = []
    for idx, match in enumerate(matches):
        alt_text = (match.group(1) or "Scientific diagram").strip()
        raw_query = match.group(2).strip()

        if idx >= max_diagrams:
            replacements.append((match.span(), f"> *Diagram: {alt_text}*"))
            continue

        slug = _slugify(raw_query or alt_text)
        base_path = f"courses/{course_id}/topics/{topic_id}/diagrams/{idx + 1}_{slug}"
        final_url: Optional[str] = None

        # 1. Try Wikimedia Commons open-source SVG/PNG first
        wiki_asset = _search_wikimedia_diagram(raw_query or alt_text)
        if wiki_asset is not None:
            file_bytes, ext, mime = wiki_asset
            try:
                final_url = storage_helper.upload_file(
                    file_bytes, f"{base_path}.{ext}", content_type=mime
                )
                logger.info(f"Mirrored Wikimedia diagram for topic {topic_id}: {final_url}")
            except Exception as e:
                logger.error(f"Failed to upload Wikimedia diagram to OCI: {e}")

        # 2. Fallback to AI image generation (agy or Gemini)
        if not final_url:
            try:
                provider = LLMProviderFactory.get_provider(
                    provider_name=resolved_provider, api_key=api_key
                )
                img_prompt = (
                    f"Create a clean, high-contrast educational textbook diagram illustration for: "
                    f"{alt_text}. Topic context: {raw_query.replace('-', ' ')}. "
                    "Use clear anatomical/structural layout on a clean light background without garbled text."
                )
                img_bytes = provider.generate_image(img_prompt, prefix=f"diagram_{topic_id}_{idx + 1}")
                if img_bytes:
                    final_url = storage_helper.upload_image(img_bytes, base_path)
                    logger.info(f"Generated AI diagram for topic {topic_id}: {final_url}")
            except Exception as e:
                logger.error(f"AI diagram fallback failed for topic {topic_id}: {e}")

        if final_url:
            replacements.append((match.span(), f"![{alt_text}]({final_url})"))
        else:
            replacements.append((match.span(), f"> *Diagram: {alt_text}*"))

    # Apply replacements from end to start so offsets stay valid
    result = markdown_text
    for (start, end), replacement in reversed(replacements):
        result = result[:start] + replacement + result[end:]
    return result


def format_pending_diagrams(markdown_text: str) -> str:
    """Render unresolved `diagram://` placeholders cleanly while background generation runs."""
    if not markdown_text or "diagram://" not in markdown_text:
        return markdown_text
    return DIAGRAM_PATTERN.sub(
        lambda m: f"> *Generating diagram: {(m.group(1) or 'Scientific diagram').strip()}...*",
        markdown_text,
    )


def _resolve_and_update_topic_diagrams(
    course_id: int,
    topic_id: int,
    content_id: int,
    markdown_text: str,
    api_key: Optional[str],
    provider_name: Optional[str],
) -> None:
    """Resolve `diagram://` placeholders and persist updated Markdown in an isolated DB session."""
    from extensions import SessionLocal
    from models.content import Content
    from utils.cache_helper import invalidate_cache

    updated_markdown = resolve_diagram_placeholders(
        markdown_text,
        course_id=course_id,
        topic_id=topic_id,
        api_key=api_key,
        provider_name=provider_name,
    )
    if updated_markdown == markdown_text:
        return

    db = SessionLocal()
    try:
        row = db.query(Content).filter(Content.id == content_id).first()
        if not row:
            row = db.query(Content).filter(Content.topic_id == topic_id).first()
        if row:
            row.content = updated_markdown
            db.commit()
            invalidate_cache(f"content:topic:{topic_id}")
            logger.info(f"Updated topic {topic_id} content with resolved diagrams")
    except Exception as e:
        db.rollback()
        logger.error(f"Failed saving background diagrams for topic {topic_id}: {e}")
    finally:
        db.close()


def queue_topic_diagrams(
    course_id: int,
    topic_id: int,
    content_id: int,
    markdown_text: str,
    api_key: Optional[str] = None,
) -> None:
    """Queue `diagram://` resolution in the background so content generation stays under HTTP timeouts."""
    if not markdown_text or "diagram://" not in markdown_text:
        return

    from services.background_task_service import background_task_service

    resolved_provider = get_current_llm_provider()
    background_task_service.run_in_background(
        _resolve_and_update_topic_diagrams,
        course_id,
        topic_id,
        content_id,
        markdown_text,
        api_key,
        resolved_provider,
    )
