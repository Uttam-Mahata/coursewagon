"""Resolve `diagram://...` placeholders in generated Markdown using Wikimedia Commons SVGs with AI image fallback."""

from datetime import datetime, timedelta
import logging
import re
from typing import Optional

import requests

from utils.llm_provider import (
    LLMProviderFactory,
    QuotaExhaustedError,
    get_current_llm_provider,
)

logger = logging.getLogger(__name__)

WIKIMEDIA_API_URL = "https://commons.wikimedia.org/w/api.php"
WIKIMEDIA_HEADERS = {
    "User-Agent": "CourseWagon/1.0 (https://coursewagon.gradientgeeks.com; educational diagram fetcher)"
}
DIAGRAM_PATTERN = re.compile(r"!\[([^\]]*)\]\(diagram://([^)\s]+)\)")
_STOPWORDS = {
    "a", "an", "and", "anterior", "by", "chart", "coronal", "cross", "diagram",
    "diagrams", "figure", "for", "from", "graph", "human", "illustration", "in",
    "into", "labeled", "labelled", "of", "on", "or", "overview", "posterior",
    "sagittal", "section", "sectional", "show", "showing", "shows", "structure",
    "structures", "surrounding", "the", "to", "view", "with",
}


def _slugify(text: str, max_len: int = 40) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return (slug[:max_len] or "diagram").strip("-")


def _build_wikimedia_queries(query: str) -> list[str]:
    """Build progressive search queries from detailed slugs/descriptions."""
    clean_query = re.sub(r"[^a-zA-Z0-9\s]+", " ", query.replace("-", " ").replace("_", " "))
    words = [w for w in clean_query.split() if len(w) > 1]
    if not words:
        return []

    candidates: list[str] = []
    if len(words) <= 5:
        candidates.append(" ".join(words))

    keywords = [w for w in words if w.lower() not in _STOPWORDS]
    if not keywords:
        keywords = words

    for size in (4, 3, 2):
        if len(keywords) >= size:
            q = " ".join(keywords[:size])
            if q not in candidates:
                candidates.append(q)

    if not candidates:
        candidates.append(" ".join(keywords))
    return candidates


def _search_wikimedia_diagram(query: str) -> Optional[tuple[bytes, str, str]]:
    """
    Search Wikimedia Commons for a scientific SVG (or PNG/JPEG/WebP fallback) matching `query`.
    Returns (file_bytes, extension, content_type) or None if nothing suitable is found.
    """
    search_queries = _build_wikimedia_queries(query)
    if not search_queries:
        return None

    mime_priority = {
        "image/svg+xml": (0, "svg"),
        "image/png": (1, "png"),
        "image/jpeg": (2, "jpg"),
        "image/webp": (3, "webp"),
    }

    for base_query in search_queries:
        for suffix in ("diagram svg", "svg", "diagram", ""):
            gsrsearch = f"{base_query} {suffix}".strip()
            params = {
                "action": "query",
                "generator": "search",
                "gsrnamespace": "6",  # File: namespace
                "gsrsearch": gsrsearch,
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
                    if mime in mime_priority and url.startswith("https://"):
                        rank, ext = mime_priority[mime]
                        candidates.append((rank, url, ext, mime))

                candidates.sort(key=lambda item: item[0])
                for _, url, ext, mime in candidates:
                    dl = requests.get(url, headers=WIKIMEDIA_HEADERS, timeout=10)
                    if dl.status_code == 200 and dl.content:
                        return dl.content, ext, mime
            except Exception as e:
                logger.warning(f"Wikimedia diagram lookup failed for '{gsrsearch}': {e}")

    return None


def _enqueue_diagram_job(
    course_id: int,
    topic_id: int,
    placeholder_index: int,
    alt_text: str,
    raw_query: str,
    img_prompt: str,
    provider_name: str,
    retry_after_seconds: int,
    error_message: str,
) -> None:
    """Persist a deferred diagram generation job in TiDB for background retry."""
    from extensions import SessionLocal
    from models.diagram_job import DiagramJob

    db = SessionLocal()
    try:
        existing = (
            db.query(DiagramJob)
            .filter(
                DiagramJob.topic_id == topic_id,
                DiagramJob.placeholder_index == placeholder_index,
                DiagramJob.status.in_(["pending", "processing"]),
            )
            .first()
        )
        now = datetime.utcnow()
        retry_at = now + timedelta(seconds=max(60, int(retry_after_seconds)))
        if existing:
            existing.next_retry_at = retry_at
            existing.last_error = error_message[:1000]
            existing.updated_at = now
        else:
            db.add(
                DiagramJob(
                    course_id=course_id,
                    topic_id=topic_id,
                    placeholder_index=placeholder_index,
                    alt_text=alt_text[:500],
                    raw_query=raw_query[:500],
                    img_prompt=img_prompt,
                    provider_name=provider_name,
                    status="pending",
                    attempts=0,
                    max_attempts=10,
                    next_retry_at=retry_at,
                    last_error=error_message[:1000],
                    created_at=now,
                    updated_at=now,
                )
            )
        db.commit()
        logger.info(f"Enqueued deferred diagram job for topic {topic_id} (#{placeholder_index}) at {retry_at.isoformat()}Z")
    except Exception as e:
        db.rollback()
        logger.warning(f"Could not enqueue diagram job for topic {topic_id}: {e}")
    finally:
        db.close()


def resolve_diagram_placeholders(
    markdown_text: str,
    course_id: int,
    topic_id: int,
    api_key: Optional[str] = None,
    provider_name: Optional[str] = None,
    max_diagrams: int = 3,
    enqueue_on_failure: bool = False,
) -> str:
    """
    Replace `![alt](diagram://query)` placeholders with OCI-hosted diagram URLs.

    Priority:
    1. Wikimedia Commons SVG/PNG/JPEG/WebP -> mirrored to OCI
    2. AI raster image via LLMProviderFactory.get_provider(...).generate_image(...) -> uploaded to OCI
    3. Clean text fallback if both fail (optionally enqueueing a retry job in DB)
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

        # 1. Try Wikimedia Commons open-source diagram first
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
            img_prompt = (
                f"Create a clean, high-contrast educational textbook diagram illustration for: "
                f"{alt_text}. Topic context: {raw_query.replace('-', ' ')}. "
                "Use clear anatomical/structural layout on a clean light background without garbled text."
            )
            try:
                provider = LLMProviderFactory.get_provider(
                    provider_name=resolved_provider, api_key=api_key
                )
                img_bytes = provider.generate_image(
                    img_prompt,
                    prefix=f"diagram_{topic_id}_{idx + 1}",
                    raise_on_quota=enqueue_on_failure,
                )
                if img_bytes:
                    final_url = storage_helper.upload_image(img_bytes, base_path)
                    logger.info(f"Generated AI diagram for topic {topic_id}: {final_url}")
                elif enqueue_on_failure:
                    _enqueue_diagram_job(
                        course_id=course_id,
                        topic_id=topic_id,
                        placeholder_index=idx + 1,
                        alt_text=alt_text,
                        raw_query=raw_query,
                        img_prompt=img_prompt,
                        provider_name=resolved_provider,
                        retry_after_seconds=900,
                        error_message="Image generation returned empty output",
                    )
            except QuotaExhaustedError as qe:
                logger.warning(f"AI diagram quota exhausted for topic {topic_id}: {qe}")
                if enqueue_on_failure:
                    _enqueue_diagram_job(
                        course_id=course_id,
                        topic_id=topic_id,
                        placeholder_index=idx + 1,
                        alt_text=alt_text,
                        raw_query=raw_query,
                        img_prompt=img_prompt,
                        provider_name=resolved_provider,
                        retry_after_seconds=qe.retry_after_seconds,
                        error_message=str(qe),
                    )
            except Exception as e:
                logger.error(f"AI diagram fallback failed for topic {topic_id}: {e}")
                if enqueue_on_failure:
                    _enqueue_diagram_job(
                        course_id=course_id,
                        topic_id=topic_id,
                        placeholder_index=idx + 1,
                        alt_text=alt_text,
                        raw_query=raw_query,
                        img_prompt=img_prompt,
                        provider_name=resolved_provider,
                        retry_after_seconds=900,
                        error_message=str(e),
                    )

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

    try:
        updated_markdown = resolve_diagram_placeholders(
            markdown_text,
            course_id=course_id,
            topic_id=topic_id,
            api_key=api_key,
            provider_name=provider_name,
            enqueue_on_failure=True,
        )
        if updated_markdown != markdown_text:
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
    finally:
        try:
            from services.content_service import set_generation_stage

            set_generation_stage(topic_id, "completed")
        except Exception:
            pass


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


def _patch_topic_diagram_markdown(topic_id: int, alt_text: str, final_url: str) -> None:
    """Replace the fallback text marker (or pending diagram:// link) in Content with the resolved image URL."""
    from extensions import SessionLocal
    from models.content import Content
    from utils.cache_helper import invalidate_cache

    db = SessionLocal()
    try:
        row = db.query(Content).filter(Content.topic_id == topic_id).first()
        if not row or not row.content:
            return
        fallback_marker = f"> *Diagram: {alt_text}*"
        image_md = f"![{alt_text}]({final_url})"
        if fallback_marker in row.content:
            row.content = row.content.replace(fallback_marker, image_md, 1)
        else:
            escaped_alt = re.escape(alt_text)
            row.content = re.sub(
                rf"!\[{escaped_alt}\]\(diagram://[^)\s]+\)",
                image_md,
                row.content,
                count=1,
            )
        db.commit()
        invalidate_cache(f"content:topic:{topic_id}")
        logger.info(f"Patched deferred diagram into topic {topic_id}: {final_url}")
    except Exception as e:
        db.rollback()
        logger.error(f"Failed patching deferred diagram for topic {topic_id}: {e}")
    finally:
        db.close()


def process_pending_diagram_jobs(limit: int = 5) -> int:
    """Process due deferred diagram jobs from TiDB; returns number of completed jobs."""
    from extensions import SessionLocal
    from models.diagram_job import DiagramJob
    from utils.unified_storage_helper import storage_helper

    now = datetime.utcnow()
    db = SessionLocal()
    try:
        jobs = (
            db.query(DiagramJob)
            .filter(
                DiagramJob.status == "pending",
                DiagramJob.next_retry_at <= now,
            )
            .order_by(DiagramJob.next_retry_at.asc())
            .limit(limit)
            .all()
        )
        job_ids = [j.id for j in jobs]
        for job in jobs:
            job.status = "processing"
            job.updated_at = now
        db.commit()
    except Exception as e:
        db.rollback()
        logger.warning(f"Failed fetching pending diagram jobs: {e}")
        return 0
    finally:
        db.close()

    completed = 0
    for job_id in job_ids:
        db = SessionLocal()
        try:
            job = db.query(DiagramJob).filter(DiagramJob.id == job_id).first()
            if not job:
                continue

            slug = _slugify(job.raw_query or job.alt_text)
            base_path = f"courses/{job.course_id}/topics/{job.topic_id}/diagrams/{job.placeholder_index}_{slug}"
            final_url: Optional[str] = None

            wiki_asset = _search_wikimedia_diagram(job.raw_query or job.alt_text)
            if wiki_asset is not None:
                file_bytes, ext, mime = wiki_asset
                final_url = storage_helper.upload_file(
                    file_bytes, f"{base_path}.{ext}", content_type=mime
                )

            if not final_url:
                provider = LLMProviderFactory.get_provider(provider_name=job.provider_name)
                img_bytes = provider.generate_image(
                    job.img_prompt,
                    prefix=f"diagram_{job.topic_id}_{job.placeholder_index}",
                    raise_on_quota=True,
                )
                if img_bytes:
                    final_url = storage_helper.upload_image(img_bytes, base_path)

            if final_url:
                _patch_topic_diagram_markdown(job.topic_id, job.alt_text, final_url)
                job.status = "completed"
                job.result_url = final_url
                job.last_error = None
                job.updated_at = datetime.utcnow()
                db.commit()
                completed += 1
            else:
                job.attempts += 1
                if job.attempts >= job.max_attempts:
                    job.status = "failed"
                else:
                    delay = min(3600, 300 * (2 ** min(job.attempts, 4)))
                    job.status = "pending"
                    job.next_retry_at = datetime.utcnow() + timedelta(seconds=delay)
                job.last_error = "No image generated on retry"
                job.updated_at = datetime.utcnow()
                db.commit()
        except QuotaExhaustedError as qe:
            job = db.query(DiagramJob).filter(DiagramJob.id == job_id).first()
            if job:
                job.status = "pending"
                job.next_retry_at = datetime.utcnow() + timedelta(seconds=qe.retry_after_seconds)
                job.last_error = str(qe)[:1000]
                job.updated_at = datetime.utcnow()
                db.commit()
        except Exception as e:
            db.rollback()
            job = db.query(DiagramJob).filter(DiagramJob.id == job_id).first()
            if job:
                job.attempts += 1
                if job.attempts >= job.max_attempts:
                    job.status = "failed"
                else:
                    delay = min(3600, 300 * (2 ** min(job.attempts, 4)))
                    job.status = "pending"
                    job.next_retry_at = datetime.utcnow() + timedelta(seconds=delay)
                job.last_error = str(e)[:1000]
                job.updated_at = datetime.utcnow()
                db.commit()
        finally:
            db.close()

    return completed
