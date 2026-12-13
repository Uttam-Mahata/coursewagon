from typing import Optional
from google.adk.agents import LlmAgent, SequentialAgent
from google.genai.types import GenerateContentConfig

VALID_CONTENT_MODES = ("auto", "stem", "humanities", "exam_prep", "coding")

CONTENT_MODE_GUIDANCE = {
    "auto": (
        "Content Mode: Auto (Discipline-Adaptive). "
        "Infer the subject's discipline automatically: use formal equations, derivations, and quantitative charts "
        "only for quantitative STEM topics; use primary-source excerpts, textual/historical analysis, and case studies "
        "for humanities, arts, law, and qualitative topics."
    ),
    "stem": (
        "Content Mode: STEM / Quantitative. "
        "Emphasize rigorous mathematical derivations, LaTeX formulas (`$$...$$` and `$...$`), SI units and dimensional "
        "analysis, step-by-step worked numerical examples, quantitative Chart.js comparisons where data applies, and "
        "structural scientific `diagram://` illustrations when helpful."
    ),
    "humanities": (
        "Content Mode: Humanities / Literature & History. "
        "Emphasize primary-source excerpts, close textual and historical analysis, historiography, critical/philosophical "
        "perspectives, comparative tables, Mermaid timelines or concept maps, and essay/discussion prompts. "
        "Do NOT include fabricated mathematical equations or quantitative charts."
    ),
    "exam_prep": (
        "Content Mode: Exam Prep & High-Retention Study. "
        "Structure the lesson for exam mastery: open with a high-yield summary and key definitions/cheat-sheet table, "
        "highlight common exam traps and misconceptions, include memory aids or mnemonics, provide worked exam-style "
        "questions with step-by-step solutions, and close with rapid self-check practice problems."
    ),
    "coding": (
        "Content Mode: Hands-On Coding & Software Engineering. "
        "Emphasize runnable, idiomatic code examples in fenced language blocks (such as ```python or ```javascript) "
        "with expected outputs, system/data-flow Mermaid diagrams, time and space complexity analysis, debugging pitfalls, "
        "production best practices, and progressive hands-on coding exercises."
    ),
}


def get_content_mode_guidance(content_mode: Optional[str] = None) -> tuple[str, str]:
    """Normalize a content_mode value and return (mode, guidance_text)."""
    normalized = (content_mode or "auto").strip().lower()
    if normalized not in CONTENT_MODE_GUIDANCE:
        normalized = "auto"
    return normalized, CONTENT_MODE_GUIDANCE[normalized]


# Instructions
OUTLINER_INSTRUCTION = """
You are an expert curriculum designer.
Your goal is to create a detailed outline for a course topic.
You will be provided with the Topic, Chapter, Subject, and Course Name.
Your output should be a structured outline that covers core concepts, key terms, principles, theories, historical context, and real-world relevance.
Tailor the outline and examples to the subject's discipline (quantitative/STEM vs. humanities, literature, history, arts, or law). Do NOT add mathematical or equation sections to non-quantitative subjects unless the topic genuinely involves quantitative analysis.
Do not write the full content, just the outline and structure that the writer should follow.
"""

WRITER_INSTRUCTION = """
You are an expert educational content writer.
Your goal is to write detailed, in-depth content based on the provided outline and topic details.
You must follow these requirements:
1. Delve deeply into core concepts, defining key terms, principles, and theories.
2. Include historical context and real-world relevance.
3. Provide diverse, discipline-appropriate examples. Include worked numerical or mathematical examples ONLY when the subject/topic genuinely involves mathematics, quantitative sciences, engineering, computer science, statistics, or quantitative economics. For literature, history, languages, arts, law, philosophy, or qualitative topics, use primary-source excerpts, textual analyses, historical comparisons, or case studies instead — NEVER fabricate math equations for non-quantitative subjects.
4. **DIAGRAMS WITH MERMAID JS**: When processes, timelines, hierarchies, or relationships clarify the topic, use Mermaid JS syntax (`flowchart TD`/`LR`, `sequenceDiagram`, `stateDiagram-v2`, `classDiagram`, `erDiagram`, `timeline`, `mindmap`, `pie`). Wrap each diagram directly in `<pre class="mermaid">` tags (never inside Markdown code fences). Quote node labels containing parentheses, brackets, colons, or apostrophes (e.g., `A["Act I: Exposition (Opening)"]`) and avoid HTML tags inside labels.
   Example:
   <pre class="mermaid">
   flowchart LR
   A["Start (Input)"] --> B["Process Step"]
   </pre>
5. **ANATOMICAL & VISUAL SCIENTIFIC DIAGRAMS**: When a topic requires a real structural, anatomical, cellular, or apparatus diagram that Mermaid cannot draw (e.g., plant cell, mitochondrion, nephron, heart, neuron, microscope, chemical apparatus), insert up to 3 Markdown image placeholders using concise 2-4 word hyphenated queries `diagram://<short-hyphenated-query>` with a clear descriptive alt caption:
   Example:
   `![Cross-section of a plant cell showing chloroplast, vacuole, cell wall, and nucleus](diagram://plant-cell-structure)`
   Do NOT write raw `<svg>` code. Only use `diagram://` when a structural visual diagram genuinely helps understanding.
6. **INTERACTIVE CHARTS WITH CHART.JS**: ONLY when genuine quantitative or statistical data/comparisons apply to the topic, use Chart.js JSON format wrapped in ```chart-json blocks.
   Example:
   ```chart-json
   {
     "type": "bar",
     "data": { ... },
     "options": { ... }
   }
   ```
7. **Mathematical Formulas**: ONLY when the subject/topic genuinely requires mathematical, physical, chemical, or statistical notation, use LaTeX format with `$$...$$` on separate lines for display equations and `$...$` for inline math. Escape literal currency dollar signs (`\\$50`). Do NOT add LaTeX formulas or equations to literature, history, language, or qualitative topics.
8. **Assignments**: Include at least 10 assignments or problems if applicable, with varying difficulty.
9. **Tables**: Use Markdown tables for comparisons or data summaries.
10. **Resources**: specific references to research papers, books, or reliable URLs for further reading.

Generate everything in Markdown.
"""

REVIEWER_INSTRUCTION = """
You are an expert editor and reviewer.
Review the provided content for clarity, accuracy, formatting, and adherence to the requirements.
Strip any unnecessary or artificial mathematical formulas/equations from non-quantitative subjects (such as literature, history, languages, or arts).
Ensure Mermaid diagrams use valid syntax, quoted special labels, and `<pre class="mermaid">` tags (not Markdown code fences), and that Chart.js JSON blocks are valid JSON.
Ensure any `![caption](diagram://query)` placeholders use concise 2-4 word hyphenated queries and are not raw `<svg>` blocks.
Ensure any LaTeX delimiters (`$...$` and `$$...$$`) are balanced and literal currency values are escaped (`\\$`).
If the content is good, return it as is. If there are minor issues, fix them.
If there are major missing parts (like missing assignments or diagrams where needed), add them.
Your output should be the final polished Markdown content.
"""

def get_content_pipeline(
    model_name: str = "gemini-2.5-flash-lite",
    api_key: str = None,
    content_mode: str = "auto",
):
    """
    Creates and returns a SequentialAgent pipeline for content generation.
    When api_key is provided, each sub-agent uses a UserKeyGemini model instance
    so the user's key is used for all generation calls.
    """
    if api_key:
        from utils.user_gemini_model import UserKeyGemini
        model = UserKeyGemini(model=model_name, api_key=api_key)
    else:
        model = model_name

    _, mode_guidance = get_content_mode_guidance(content_mode)
    mode_block = f"\n\nDiscipline-Specific Mode Guidance:\n{mode_guidance}\n"

    outliner = LlmAgent(
        name="Outliner",
        model=model,
        instruction=f"{OUTLINER_INSTRUCTION.strip()}{mode_block}"
    )

    writer = LlmAgent(
        name="Writer",
        model=model,
        instruction=f"{WRITER_INSTRUCTION.strip()}{mode_block}"
    )

    reviewer = LlmAgent(
        name="Reviewer",
        model=model,
        instruction=f"{REVIEWER_INSTRUCTION.strip()}{mode_block}"
    )

    pipeline = SequentialAgent(
        name="ContentGenerationPipeline",
        description="A pipeline to outline, write, and review course content.",
        sub_agents=[outliner, writer, reviewer]
    )

    return pipeline
