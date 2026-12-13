"""Course and chapter export service supporting Markdown (.md) and print-ready HTML (.html)."""

from datetime import datetime, timezone
import html
import logging
import re
from typing import Any, Optional

from sqlalchemy.orm import Session

from repositories.chapter_repo import ChapterRepository
from repositories.content_repo import ContentRepository
from repositories.course_repo import CourseRepository
from repositories.subject_repo import SubjectRepository
from repositories.topic_repo import TopicRepository
from utils.diagram_helper import format_pending_diagrams

logger = logging.getLogger(__name__)

VALID_EXPORT_FORMATS = ("markdown", "html")

_MERMAID_BLOCK_RE = re.compile(
    r'<pre\s+class=["\']mermaid["\']\s*>(.*?)</pre>',
    re.DOTALL | re.IGNORECASE,
)


def slugify_filename(name: str, fallback: str = "export", max_len: int = 64) -> str:
    """Convert an arbitrary title into a safe lowercase ASCII filename stem."""
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", (name or "").strip().lower()).strip("-")
    return (cleaned[:max_len].strip("-") or fallback)


def _render_inline_markdown(text: str) -> str:
    """Render inline Markdown formatting onto an HTML-escaped string."""
    escaped = html.escape(text, quote=True)

    # Extract inline code spans first so inner markdown markers are not altered
    code_tokens: list[str] = []

    def _stash_code(match: re.Match) -> str:
        idx = len(code_tokens)
        code_tokens.append(f"<code>{match.group(1)}</code>")
        return f"\x00CODE{idx}\x00"

    escaped = re.sub(r"`([^`]+)`", _stash_code, escaped)

    # Images: ![alt](url)
    escaped = re.sub(
        r"!\[([^\]]*)\]\(([^)\s]+)\)",
        lambda m: f'<img src="{m.group(2)}" alt="{m.group(1)}" />',
        escaped,
    )
    # Links: [label](url)
    escaped = re.sub(
        r"\[([^\]]+)\]\(([^)\s]+)\)",
        lambda m: f'<a href="{m.group(2)}" target="_blank" rel="noopener noreferrer">{m.group(1)}</a>',
        escaped,
    )
    # Bold + Italic
    escaped = re.sub(r"\*\*\*(.+?)\*\*\*", r"<strong><em>\1</em></strong>", escaped)
    # Bold
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"__(.+?)__", r"<strong>\1</strong>", escaped)
    # Italic
    escaped = re.sub(r"(?<!\*)\*([^*]+?)\*(?!\*)", r"<em>\1</em>", escaped)
    escaped = re.sub(r"(?<!_)_([^_]+?)_(?!_)", r"<em>\1</em>", escaped)

    for idx, code_html in enumerate(code_tokens):
        escaped = escaped.replace(f"\x00CODE{idx}\x00", code_html)
    return escaped


def _is_table_separator(line: str) -> bool:
    stripped = line.strip()
    if "|" not in stripped:
        return False
    cells = [c.strip() for c in stripped.strip("|").split("|")]
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", c) for c in cells)


def _split_table_row(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def markdown_to_html(md_text: str) -> str:
    """Convert Markdown (including tables, code blocks, lists, blockquotes, and Mermaid blocks) to HTML."""
    if not md_text:
        return ""

    # Preserve <pre class="mermaid">...</pre> blocks verbatim
    mermaid_blocks: list[str] = []

    def _stash_mermaid(match: re.Match) -> str:
        idx = len(mermaid_blocks)
        body = html.escape(match.group(1).strip())
        mermaid_blocks.append(f'<pre class="mermaid">{body}</pre>')
        return f"\n\x00MERMAID{idx}\x00\n"

    text = _MERMAID_BLOCK_RE.sub(_stash_mermaid, md_text.replace("\r\n", "\n"))
    lines = text.split("\n")

    out: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Stashed Mermaid block
        mermaid_match = re.fullmatch(r"\x00MERMAID(\d+)\x00", stripped)
        if mermaid_match:
            out.append(mermaid_blocks[int(mermaid_match.group(1))])
            i += 1
            continue

        # Fenced code block
        fence_match = re.match(r"^```([\w-]*)\s*$", stripped)
        if fence_match:
            lang = fence_match.group(1).strip()
            code_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            if i < n:
                i += 1  # consume closing fence
            class_attr = f' class="language-{html.escape(lang)}"' if lang else ""
            out.append(f"<pre><code{class_attr}>{html.escape(chr(10).join(code_lines))}</code></pre>")
            continue

        # Horizontal rule
        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
            out.append("<hr />")
            i += 1
            continue

        # Headings (# through ######)
        heading_match = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if heading_match:
            level = len(heading_match.group(1))
            content = _render_inline_markdown(heading_match.group(2).strip())
            out.append(f"<h{level}>{content}</h{level}>")
            i += 1
            continue

        # Markdown table
        if "|" in stripped and i + 1 < n and _is_table_separator(lines[i + 1]):
            headers = _split_table_row(stripped)
            i += 2
            rows: list[list[str]] = []
            while i < n and "|" in lines[i].strip() and lines[i].strip():
                rows.append(_split_table_row(lines[i]))
                i += 1
            thead = "".join(f"<th>{_render_inline_markdown(h)}</th>" for h in headers)
            tbody_rows = []
            for row in rows:
                cells = "".join(f"<td>{_render_inline_markdown(c)}</td>" for c in row)
                tbody_rows.append(f"<tr>{cells}</tr>")
            out.append(
                f"<table><thead><tr>{thead}</tr></thead>"
                f"<tbody>{''.join(tbody_rows)}</tbody></table>"
            )
            continue

        # Blockquote
        if stripped.startswith(">"):
            quote_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                quote_lines.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            rendered_quote = "<br />".join(_render_inline_markdown(q) for q in quote_lines)
            out.append(f"<blockquote><p>{rendered_quote}</p></blockquote>")
            continue

        # Unordered list
        if re.match(r"^[-*+]\s+", stripped):
            items: list[str] = []
            while i < n and re.match(r"^[-*+]\s+", lines[i].strip()):
                item_text = re.sub(r"^[-*+]\s+", "", lines[i].strip())
                items.append(f"<li>{_render_inline_markdown(item_text)}</li>")
                i += 1
            out.append(f"<ul>{''.join(items)}</ul>")
            continue

        # Ordered list
        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < n and re.match(r"^\d+\.\s+", lines[i].strip()):
                item_text = re.sub(r"^\d+\.\s+", "", lines[i].strip())
                items.append(f"<li>{_render_inline_markdown(item_text)}</li>")
                i += 1
            out.append(f"<ol>{''.join(items)}</ol>")
            continue

        # Paragraph (collect consecutive plain lines)
        para_lines: list[str] = [stripped]
        i += 1
        while i < n:
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt.startswith("#")
                or nxt.startswith("```")
                or nxt.startswith(">")
                or re.match(r"^[-*+]\s+", nxt)
                or re.match(r"^\d+\.\s+", nxt)
                or re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", nxt)
                or re.fullmatch(r"\x00MERMAID(\d+)\x00", nxt)
                or ("|" in nxt and i + 1 < n and _is_table_separator(lines[i + 1]))
            ):
                break
            para_lines.append(nxt)
            i += 1
        out.append(f"<p>{_render_inline_markdown(' '.join(para_lines))}</p>")

    return "\n".join(out)


def wrap_print_html(title: str, body_html: str, subtitle: Optional[str] = None) -> str:
    """Wrap rendered HTML body in a clean, print-ready HTML5 document."""
    safe_title = html.escape(title or "Course Export")
    subtitle_html = f'<p class="doc-subtitle">{html.escape(subtitle)}</p>' if subtitle else ""
    exported_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{safe_title}</title>
  <style>
    :root {{
      color-scheme: light;
      --text: #111827;
      --muted: #4b5563;
      --border: #d1d5db;
      --bg-subtle: #f9fafb;
      --accent: #1d4ed8;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Georgia, serif;
      color: var(--text);
      line-height: 1.65;
      max-width: 860px;
      margin: 0 auto;
      padding: 2rem 1.5rem 4rem;
      background: #ffffff;
    }}
    .doc-header {{
      border-bottom: 2px solid var(--border);
      padding-bottom: 1rem;
      margin-bottom: 2rem;
    }}
    .doc-subtitle {{
      color: var(--muted);
      margin: 0.25rem 0 0;
      font-size: 0.95rem;
    }}
    .doc-meta {{
      color: var(--muted);
      font-size: 0.85rem;
      margin-top: 0.5rem;
    }}
    h1, h2, h3, h4 {{
      color: #0f172a;
      line-height: 1.3;
      margin-top: 1.75rem;
      margin-bottom: 0.65rem;
      page-break-after: avoid;
      break-after: avoid;
    }}
    h1 {{ font-size: 2rem; margin-top: 0; }}
    h2 {{ font-size: 1.5rem; border-bottom: 1px solid var(--border); padding-bottom: 0.3rem; }}
    h3 {{ font-size: 1.25rem; }}
    h4 {{ font-size: 1.05rem; }}
    p {{ margin: 0.65rem 0; }}
    a {{ color: var(--accent); text-decoration: underline; }}
    code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 0.9em;
      background: var(--bg-subtle);
      border: 1px solid #e5e7eb;
      border-radius: 4px;
      padding: 0.1rem 0.35rem;
    }}
    pre {{
      background: var(--bg-subtle);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 0.9rem 1rem;
      overflow-x: auto;
      page-break-inside: avoid;
      break-inside: avoid;
    }}
    pre code {{
      background: transparent;
      border: none;
      padding: 0;
    }}
    blockquote {{
      margin: 1rem 0;
      padding: 0.5rem 1rem;
      border-left: 4px solid var(--accent);
      background: var(--bg-subtle);
      color: var(--muted);
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      margin: 1rem 0;
      font-size: 0.95rem;
      page-break-inside: avoid;
      break-inside: avoid;
    }}
    th, td {{
      border: 1px solid var(--border);
      padding: 0.5rem 0.75rem;
      text-align: left;
    }}
    th {{
      background: var(--bg-subtle);
      font-weight: 600;
    }}
    img {{
      max-width: 100%;
      height: auto;
      display: block;
      margin: 1rem auto;
      page-break-inside: avoid;
      break-inside: avoid;
    }}
    hr {{
      border: none;
      border-top: 1px solid var(--border);
      margin: 2rem 0;
    }}
    @media print {{
      body {{
        max-width: none;
        padding: 0;
        font-size: 11pt;
      }}
      .page-break {{
        page-break-before: always;
        break-before: page;
      }}
      a {{ color: inherit; text-decoration: none; }}
    }}
  </style>
</head>
<body>
  <header class="doc-header">
    <h1>{safe_title}</h1>
    {subtitle_html}
    <div class="doc-meta">Exported from CourseWagon on {exported_at}</div>
  </header>
  <main>
{body_html}
  </main>
</body>
</html>
"""


def build_course_markdown(course: Any, subjects_tree: list[dict]) -> str:
    """Assemble a complete Markdown bundle for a course and its subjects/chapters/topics."""
    course_name = getattr(course, "name", "Untitled Course")
    course_desc = (getattr(course, "description", "") or "").strip()
    content_mode = getattr(course, "content_mode", "auto") or "auto"

    lines: list[str] = [f"# {course_name}", ""]
    if course_desc:
        lines.extend([course_desc, ""])
    lines.extend([f"**Content Mode:** `{content_mode}`", ""])

    if subjects_tree:
        lines.extend(["## Table of Contents", ""])
        for s_idx, subject in enumerate(subjects_tree, start=1):
            lines.append(f"{s_idx}. {subject['name']}")
            for c_idx, chapter in enumerate(subject.get("chapters", []), start=1):
                lines.append(f"   - {s_idx}.{c_idx} {chapter['name']}")
        lines.extend(["", "---", ""])

    for subject in subjects_tree:
        lines.extend([f"## {subject['name']}", ""])
        for chapter in subject.get("chapters", []):
            lines.extend([f"### {chapter['name']}", ""])
            topics = chapter.get("topics", [])
            if not topics:
                lines.extend(["*No topics in this chapter yet.*", ""])
                continue
            for topic in topics:
                lines.extend([f"#### {topic['name']}", ""])
                body = (topic.get("content") or "").strip()
                if body:
                    lines.extend([format_pending_diagrams(body), ""])
                else:
                    lines.extend(["*Content not yet generated.*", ""])
                lines.extend(["---", ""])

    return "\n".join(lines).rstrip() + "\n"


def build_chapter_markdown(
    course: Any,
    subject: Any,
    chapter: Any,
    topics_with_content: list[dict],
) -> str:
    """Assemble a Markdown bundle for a single chapter and all of its topics."""
    course_name = getattr(course, "name", "Untitled Course")
    subject_name = getattr(subject, "name", "Untitled Subject")
    chapter_name = getattr(chapter, "name", "Untitled Chapter")

    lines: list[str] = [
        f"# {chapter_name}",
        "",
        f"**Course:** {course_name}  ",
        f"**Subject:** {subject_name}",
        "",
        "---",
        "",
    ]

    if not topics_with_content:
        lines.extend(["*No topics in this chapter yet.*", ""])
    else:
        for topic in topics_with_content:
            lines.extend([f"## {topic['name']}", ""])
            body = (topic.get("content") or "").strip()
            if body:
                lines.extend([format_pending_diagrams(body), ""])
            else:
                lines.extend(["*Content not yet generated.*", ""])
            lines.extend(["---", ""])

    return "\n".join(lines).rstrip() + "\n"


class ExportService:
    """Builds downloadable Markdown and print-ready HTML exports for courses and chapters."""

    def __init__(self, db: Session):
        self.course_repo = CourseRepository(db)
        self.subject_repo = SubjectRepository(db)
        self.chapter_repo = ChapterRepository(db)
        self.topic_repo = TopicRepository(db)
        self.content_repo = ContentRepository(db)

    @staticmethod
    def _normalize_format(fmt: str) -> str:
        normalized = (fmt or "markdown").strip().lower()
        if normalized not in VALID_EXPORT_FORMATS:
            allowed = ", ".join(VALID_EXPORT_FORMATS)
            raise ValueError(f"Unsupported export format '{fmt}'. Must be one of: {allowed}")
        return normalized

    def export_course(self, course_id: int, fmt: str = "markdown") -> tuple[str, str, str]:
        """Export an entire course as Markdown or print-ready HTML.

        Returns (content_str, media_type, filename).
        """
        normalized_fmt = self._normalize_format(fmt)
        course = self.course_repo.get_course_by_id(course_id)
        if not course:
            raise LookupError("Course not found")

        subjects = self.subject_repo.get_subjects_by_course_id(course_id) or []
        subjects_tree: list[dict] = []
        for subject in subjects:
            chapters = self.chapter_repo.get_chapters_by_subject_id(subject.id) or []
            chapters_data: list[dict] = []
            for chapter in chapters:
                topics = self.topic_repo.get_topics_by_chapter_id(chapter.id) or []
                topics_data: list[dict] = []
                for topic in topics:
                    content_row = self.content_repo.get_content_by_topic_id(topic.id)
                    topics_data.append(
                        {
                            "id": topic.id,
                            "name": topic.name,
                            "content": content_row.content if content_row else "",
                        }
                    )
                chapters_data.append(
                    {"id": chapter.id, "name": chapter.name, "topics": topics_data}
                )
            subjects_tree.append(
                {"id": subject.id, "name": subject.name, "chapters": chapters_data}
            )

        md_bundle = build_course_markdown(course, subjects_tree)
        slug = slugify_filename(course.name, fallback=f"course-{course_id}")

        if normalized_fmt == "markdown":
            return md_bundle, "text/markdown; charset=utf-8", f"{slug}.md"

        body_html = markdown_to_html(md_bundle)
        html_doc = wrap_print_html(
            title=course.name,
            body_html=body_html,
            subtitle=(course.description or "").strip() or None,
        )
        return html_doc, "text/html; charset=utf-8", f"{slug}.html"

    def export_chapter(
        self,
        course_id: int,
        subject_id: int,
        chapter_id: int,
        fmt: str = "markdown",
    ) -> tuple[str, str, str]:
        """Export a single chapter with all topics as Markdown or print-ready HTML.

        Returns (content_str, media_type, filename).
        """
        normalized_fmt = self._normalize_format(fmt)
        course = self.course_repo.get_course_by_id(course_id)
        if not course:
            raise LookupError("Course not found")

        subject = self.subject_repo.get_subject_by_id(subject_id)
        if not subject or subject.course_id != course_id:
            raise LookupError("Subject not found")

        chapter = self.chapter_repo.get_chapter_by_id(chapter_id)
        if not chapter or chapter.subject_id != subject_id:
            raise LookupError("Chapter not found")

        topics = self.topic_repo.get_topics_by_chapter_id(chapter_id) or []
        topics_with_content: list[dict] = []
        for topic in topics:
            content_row = self.content_repo.get_content_by_topic_id(topic.id)
            topics_with_content.append(
                {
                    "id": topic.id,
                    "name": topic.name,
                    "content": content_row.content if content_row else "",
                }
            )

        md_bundle = build_chapter_markdown(course, subject, chapter, topics_with_content)
        slug = slugify_filename(chapter.name, fallback=f"chapter-{chapter_id}")

        if normalized_fmt == "markdown":
            return md_bundle, "text/markdown; charset=utf-8", f"{slug}.md"

        body_html = markdown_to_html(md_bundle)
        html_doc = wrap_print_html(
            title=chapter.name,
            body_html=body_html,
            subtitle=f"{course.name} — {subject.name}",
        )
        return html_doc, "text/html; charset=utf-8", f"{slug}.html"
