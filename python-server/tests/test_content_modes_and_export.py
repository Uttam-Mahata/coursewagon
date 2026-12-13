import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

if "dotenv" not in sys.modules:
    _dotenv_stub = types.ModuleType("dotenv")
    _dotenv_stub.load_dotenv = lambda *args, **kwargs: None
    sys.modules["dotenv"] = _dotenv_stub

if "requests" not in sys.modules:
    _req_stub = types.ModuleType("requests")
    _req_stub.get = MagicMock()
    _req_stub.post = MagicMock()
    _req_stub.head = MagicMock()
    sys.modules["requests"] = _req_stub

for _mod_name in (
    "google",
    "google.adk",
    "google.adk.agents",
    "google.genai",
    "google.genai.types",
):
    if _mod_name not in sys.modules:
        sys.modules[_mod_name] = types.ModuleType(_mod_name)

if not hasattr(sys.modules["google.adk.agents"], "LlmAgent"):
    class _FakeLlmAgent:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)

    class _FakeSequentialAgent:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)

    sys.modules["google.adk.agents"].LlmAgent = _FakeLlmAgent
    sys.modules["google.adk.agents"].SequentialAgent = _FakeSequentialAgent
    sys.modules["google.genai.types"].GenerateContentConfig = object

if "bcrypt" not in sys.modules:
    _bcrypt_stub = types.ModuleType("bcrypt")
    _bcrypt_stub.gensalt = lambda *args, **kwargs: b"salt"
    _bcrypt_stub.hashpw = lambda pw, salt: b"hash"
    _bcrypt_stub.checkpw = lambda pw, hashed: True
    sys.modules["bcrypt"] = _bcrypt_stub

if "sqlalchemy" not in sys.modules:
    _sa = types.ModuleType("sqlalchemy")
    _sa.Column = lambda *args, **kwargs: None
    _sa.Integer = object
    _sa.String = lambda *args, **kwargs: None
    _sa.Text = object
    _sa.Boolean = object
    _sa.Float = object
    _sa.DateTime = object
    _sa.ForeignKey = lambda *args, **kwargs: None
    _sa.UniqueConstraint = lambda *args, **kwargs: None
    _sa.Index = lambda *args, **kwargs: None
    _sa.CheckConstraint = lambda *args, **kwargs: None
    _sa.func = SimpleNamespace(now=lambda: None)
    _sa.text = lambda s: s
    _sa.inspect = MagicMock()
    _sa_orm = types.ModuleType("sqlalchemy.orm")
    _sa_orm.Session = object
    _sa_orm.joinedload = MagicMock()
    _sa_orm.relationship = lambda *args, **kwargs: None
    _sa_orm.backref = lambda *args, **kwargs: None
    _sa_exc = types.ModuleType("sqlalchemy.exc")
    _sa_exc.SQLAlchemyError = Exception
    sys.modules["sqlalchemy"] = _sa
    sys.modules["sqlalchemy.orm"] = _sa_orm
    sys.modules["sqlalchemy.exc"] = _sa_exc

if "extensions" not in sys.modules:
    _ext = types.ModuleType("extensions")
    _db = SimpleNamespace(
        Column=lambda *args, **kwargs: None,
        Integer=object,
        String=lambda *args, **kwargs: None,
        Text=object,
        Boolean=object,
        Float=object,
        DateTime=object,
        ForeignKey=lambda *args, **kwargs: None,
        UniqueConstraint=lambda *args, **kwargs: None,
        Index=lambda *args, **kwargs: None,
        CheckConstraint=lambda *args, **kwargs: None,
        relationship=lambda *args, **kwargs: None,
        backref=lambda *args, **kwargs: None,
        func=SimpleNamespace(now=lambda: None),
        engine=MagicMock(),
    )
    _ext.db = _db
    _ext.Base = type("Base", (), {})
    _ext.get_db = lambda: None
    _ext.SessionLocal = MagicMock()
    sys.modules["extensions"] = _ext

if "utils.unified_storage_helper" not in sys.modules:
    _ush = types.ModuleType("utils.unified_storage_helper")
    _ush.storage_helper = MagicMock()
    sys.modules["utils.unified_storage_helper"] = _ush

if "utils.gemini_helper" not in sys.modules:
    _gh = types.ModuleType("utils.gemini_helper")
    _gh.GeminiHelper = MagicMock()
    _gh.mermaid_content = lambda x: x
    _gh.chart_content = lambda x: x
    _gh.extract_markdown = lambda x: x
    sys.modules["utils.gemini_helper"] = _gh

if "models.content" not in sys.modules:
    _mc = types.ModuleType("models.content")

    class _FakeContent:
        def __init__(self, topic_id=None, content="", video_url=None, id=1):
            self.id = id
            self.topic_id = topic_id
            self.content = content
            self.video_url = video_url

    _mc.Content = _FakeContent
    sys.modules["models.content"] = _mc

for _model_mod, _cls_name in (
    ("models.subject", "Subject"),
    ("models.chapter", "Chapter"),
    ("models.topic", "Topic"),
):
    if _model_mod not in sys.modules:
        _m = types.ModuleType(_model_mod)
        setattr(_m, _cls_name, type(_cls_name, (), {}))
        sys.modules[_model_mod] = _m

from agents.content_agents import (  # noqa: E402
    CONTENT_MODE_GUIDANCE,
    VALID_CONTENT_MODES,
    get_content_mode_guidance,
    get_content_pipeline,
)
from utils.llm_provider import AgyCLIProvider, _build_content_prompt  # noqa: E402
from utils.cache_helper import cache_helper  # noqa: E402
from services.content_service import (  # noqa: E402
    ContentService,
    GENERATION_STAGE_LABELS,
    GENERATION_STATUS_TTL,
    get_generation_stage,
    set_generation_stage,
)
from services.export_service import (  # noqa: E402
    ExportService,
    build_chapter_markdown,
    build_course_markdown,
    markdown_to_html,
    slugify_filename,
    wrap_print_html,
)


class TestContentModes(unittest.TestCase):
    EXPECTED_MODES = ("auto", "stem", "humanities", "exam_prep", "coding")

    def test_all_five_content_modes_defined(self):
        from models.course import Course, VALID_CONTENT_MODES as MODEL_MODES

        self.assertEqual(set(VALID_CONTENT_MODES), set(self.EXPECTED_MODES))
        self.assertEqual(set(MODEL_MODES), set(self.EXPECTED_MODES))
        for mode in self.EXPECTED_MODES:
            self.assertIn(mode, CONTENT_MODE_GUIDANCE)
            self.assertTrue(len(CONTENT_MODE_GUIDANCE[mode]) > 40)

        course = Course()
        course.id = 1
        course.name = "Physics"
        course.description = "Mechanics"
        course.user_id = 2
        course.created_at = None
        course.has_subjects = False
        course.image_url = None
        course.content_mode = "stem"
        course.is_published = False
        course.published_at = None
        course.category = None
        course.difficulty_level = None
        course.estimated_duration_hours = None
        course.enrollment_count = 0
        course.average_rating = 0.0
        course.review_count = 0
        self.assertEqual(course.to_dict()["content_mode"], "stem")

    def test_get_content_mode_guidance_normalizes_and_falls_back(self):
        mode, text = get_content_mode_guidance("  STEM ")
        self.assertEqual(mode, "stem")
        self.assertEqual(text, CONTENT_MODE_GUIDANCE["stem"])

        mode_default, text_default = get_content_mode_guidance(None)
        self.assertEqual(mode_default, "auto")
        self.assertEqual(text_default, CONTENT_MODE_GUIDANCE["auto"])

        mode_unknown, text_unknown = get_content_mode_guidance("invalid_mode")
        self.assertEqual(mode_unknown, "auto")
        self.assertEqual(text_unknown, CONTENT_MODE_GUIDANCE["auto"])

    def test_build_content_prompt_injects_mode_guidance(self):
        for mode in self.EXPECTED_MODES:
            prompt = _build_content_prompt(
                {
                    "course_name": "Sample Course",
                    "subject_name": "Sample Subject",
                    "chapter_name": "Sample Chapter",
                    "topic_name": "Sample Topic",
                    "topic_id": 7,
                    "content_mode": mode,
                }
            )
            self.assertIn(f"Content Mode: {mode}", prompt)
            self.assertIn(CONTENT_MODE_GUIDANCE[mode], prompt)

    def test_get_content_pipeline_injects_mode_guidance_into_sub_agents(self):
        with patch("agents.content_agents.LlmAgent") as mock_llm, patch(
            "agents.content_agents.SequentialAgent"
        ) as mock_seq:
            mock_llm.side_effect = lambda **kwargs: SimpleNamespace(**kwargs)
            mock_seq.side_effect = lambda **kwargs: SimpleNamespace(**kwargs)

            pipeline = get_content_pipeline(content_mode="coding")
            self.assertEqual(len(pipeline.sub_agents), 3)
            for sub_agent in pipeline.sub_agents:
                self.assertIn(CONTENT_MODE_GUIDANCE["coding"], sub_agent.instruction)

    def test_agy_provider_injects_mode_guidance(self):
        provider = AgyCLIProvider(agy_bin="agy", model="")
        captured = {}

        def _fake_run_agy(prompt, **kwargs):
            captured["prompt"] = prompt
            return "# Result"

        with patch.object(provider, "_run_agy", side_effect=_fake_run_agy):
            out = provider.generate_content(
                {
                    "course_name": "AP History",
                    "subject_name": "World History",
                    "chapter_name": "Renaissance",
                    "topic_name": "Humanism",
                    "topic_id": 9,
                    "content_mode": "humanities",
                }
            )
        self.assertEqual(out, "# Result")
        self.assertIn(CONTENT_MODE_GUIDANCE["humanities"], captured["prompt"])
        self.assertIn("Content Mode: humanities", captured["prompt"])


class TestGenerationStages(unittest.TestCase):
    def setUp(self):
        cache_helper.clear_all()

    def test_stage_transitions_and_cache_payload(self):
        topic_id = 101
        stages = ("queued", "outlining", "writing", "resolving_diagrams", "completed")
        for stage in stages:
            payload = set_generation_stage(topic_id, stage)
            self.assertEqual(payload["topic_id"], topic_id)
            self.assertEqual(payload["stage"], stage)
            self.assertEqual(payload["label"], GENERATION_STAGE_LABELS[stage])
            self.assertIsNotNone(payload["updated_at"])

            cached = get_generation_stage(topic_id)
            self.assertEqual(cached, payload)

        with patch.object(cache_helper, "set", wraps=cache_helper.set) as mock_set:
            set_generation_stage(topic_id, "failed", "Provider timeout")
            mock_set.assert_called_once()
            args, kwargs = mock_set.call_args
            self.assertEqual(args[0], f"gen_status:topic:{topic_id}")
            self.assertEqual(kwargs.get("ttl"), GENERATION_STATUS_TTL)
            self.assertEqual(args[1]["stage"], "failed")
            self.assertEqual(args[1]["label"], "Provider timeout")

    def test_generate_content_transitions_stages_and_passes_content_mode(self):
        service = ContentService(db=MagicMock())
        service.content_repo = MagicMock()
        service.content_repo.get_content_by_topic_id.return_value = None
        service.content_repo.add_content.side_effect = lambda c: SimpleNamespace(
            id=55, topic_id=c.topic_id, content=c.content
        )
        service.topic_repo = MagicMock()
        service.topic_repo.get_topic_by_id.return_value = SimpleNamespace(id=10, name="Sorting")
        service.chapter_repo = MagicMock()
        service.chapter_repo.get_chapter_by_id.return_value = SimpleNamespace(id=5, name="Algorithms")
        service.subject_repo = MagicMock()
        service.subject_repo.get_subjects_by_course_id.return_value = [
            SimpleNamespace(id=2, name="Computer Science")
        ]
        service.course_repo = MagicMock()
        service.course_repo.get_course_by_id.return_value = SimpleNamespace(
            id=1, name="CS101", content_mode="coding"
        )

        observed_stages = []
        captured_context = {}

        orig_set_stage = set_generation_stage

        def _track_stage(topic_id, stage, detail=None):
            observed_stages.append(stage)
            return orig_set_stage(topic_id, stage, detail)

        def _fake_generate(ctx, api_key=None):
            captured_context.update(ctx)
            return "# Merge Sort\n\n![Cell](diagram://merge-sort-tree)"

        with patch("services.content_service.set_generation_stage", side_effect=_track_stage), patch(
            "services.content_service.ADKContentService.generate_content", side_effect=_fake_generate
        ), patch("services.content_service.queue_topic_diagrams") as mock_queue_diagrams:
            res = service.generate_content(1, 2, 5, 10)

        self.assertEqual(res["message"], "Content generated successfully")
        self.assertEqual(captured_context["content_mode"], "coding")
        self.assertEqual(observed_stages, ["outlining", "writing", "resolving_diagrams"])
        mock_queue_diagrams.assert_called_once()

    def test_generate_content_marks_completed_when_no_diagrams(self):
        service = ContentService(db=MagicMock())
        service.content_repo = MagicMock()
        service.content_repo.get_content_by_topic_id.return_value = None
        service.content_repo.add_content.side_effect = lambda c: SimpleNamespace(
            id=56, topic_id=c.topic_id, content=c.content
        )
        service.topic_repo = MagicMock()
        service.topic_repo.get_topic_by_id.return_value = SimpleNamespace(id=11, name="Hamlet")
        service.chapter_repo = MagicMock()
        service.chapter_repo.get_chapter_by_id.return_value = SimpleNamespace(id=6, name="Tragedy")
        service.subject_repo = MagicMock()
        service.subject_repo.get_subjects_by_course_id.return_value = [
            SimpleNamespace(id=3, name="Literature")
        ]
        service.course_repo = MagicMock()
        service.course_repo.get_course_by_id.return_value = SimpleNamespace(
            id=1, name="World Lit", content_mode="humanities"
        )

        observed_stages = []
        orig_set_stage = set_generation_stage

        def _track_stage(topic_id, stage, detail=None):
            observed_stages.append(stage)
            return orig_set_stage(topic_id, stage, detail)

        with patch("services.content_service.set_generation_stage", side_effect=_track_stage), patch(
            "services.content_service.ADKContentService.generate_content",
            return_value="# Hamlet\n\nClose reading analysis.",
        ):
            service.generate_content(1, 3, 6, 11)

        self.assertEqual(observed_stages, ["outlining", "writing", "completed"])


class TestExportFormatting(unittest.TestCase):
    def test_slugify_filename(self):
        self.assertEqual(slugify_filename("Intro to Quantum Physics!"), "intro-to-quantum-physics")
        self.assertEqual(slugify_filename("   "), "export")

    def test_build_course_and_chapter_markdown(self):
        course = SimpleNamespace(
            name="Biology 101",
            description="Foundational cellular biology.",
            content_mode="stem",
        )
        subjects_tree = [
            {
                "name": "Cell Biology",
                "chapters": [
                    {
                        "name": "Organelles",
                        "topics": [
                            {
                                "name": "Plant Cell",
                                "content": "Details here.\n![Plant cell](diagram://plant-cell)",
                            },
                            {"name": "Mitochondria", "content": ""},
                        ],
                    }
                ],
            }
        ]
        course_md = build_course_markdown(course, subjects_tree)
        self.assertIn("# Biology 101", course_md)
        self.assertIn("**Content Mode:** `stem`", course_md)
        self.assertIn("## Table of Contents", course_md)
        self.assertIn("### Organelles", course_md)
        self.assertIn("#### Plant Cell", course_md)
        self.assertIn("> *Generating diagram: Plant cell...*", course_md)
        self.assertNotIn("diagram://", course_md)
        self.assertIn("*Content not yet generated.*", course_md)

        chapter_md = build_chapter_markdown(
            course,
            SimpleNamespace(name="Cell Biology"),
            SimpleNamespace(name="Organelles"),
            [{"name": "Plant Cell", "content": "Cell walls provide **rigidity**."}],
        )
        self.assertIn("# Organelles", chapter_md)
        self.assertIn("**Course:** Biology 101", chapter_md)
        self.assertIn("## Plant Cell", chapter_md)
        self.assertIn("**rigidity**", chapter_md)

    def test_markdown_to_html_and_print_wrapper(self):
        md = (
            "# Title\n\n"
            "Intro with **bold**, *italic*, `code`, and <script>bad()</script>.\n\n"
            "- Item 1\n- Item 2\n\n"
            "| Key | Value |\n| --- | --- |\n| A | 1 |\n\n"
            "```python\nprint('hi')\n```\n\n"
            '<pre class="mermaid">\nflowchart LR\nA["Start"] --> B["End"]\n</pre>\n'
        )
        rendered = markdown_to_html(md)
        self.assertIn("<h1>Title</h1>", rendered)
        self.assertIn("<strong>bold</strong>", rendered)
        self.assertIn("<em>italic</em>", rendered)
        self.assertIn("<code>code</code>", rendered)
        self.assertNotIn("<script>", rendered)
        self.assertIn("&lt;script&gt;bad()&lt;/script&gt;", rendered)
        self.assertIn("<ul><li>Item 1</li><li>Item 2</li></ul>", rendered)
        self.assertIn("<table><thead><tr><th>Key</th><th>Value</th></tr></thead>", rendered)
        self.assertIn('<pre><code class="language-python">print(&#x27;hi&#x27;)</code></pre>', rendered)
        self.assertIn('<pre class="mermaid">flowchart LR', rendered)

        doc = wrap_print_html("Biology 101", rendered, subtitle="Study Guide")
        self.assertIn("<!DOCTYPE html>", doc)
        self.assertIn("@media print", doc)
        self.assertIn("<title>Biology 101</title>", doc)
        self.assertIn("Study Guide", doc)

    def test_export_service_course_and_chapter_formats(self):
        service = ExportService(db=MagicMock())
        service.course_repo = MagicMock()
        service.course_repo.get_course_by_id.return_value = SimpleNamespace(
            id=1, name="Algorithms 101", description="Core DS&A", content_mode="coding"
        )
        service.subject_repo = MagicMock()
        service.subject_repo.get_subjects_by_course_id.return_value = [
            SimpleNamespace(id=2, course_id=1, name="Graphs")
        ]
        service.subject_repo.get_subject_by_id.return_value = SimpleNamespace(
            id=2, course_id=1, name="Graphs"
        )
        service.chapter_repo = MagicMock()
        service.chapter_repo.get_chapters_by_subject_id.return_value = [
            SimpleNamespace(id=3, subject_id=2, name="Shortest Paths")
        ]
        service.chapter_repo.get_chapter_by_id.return_value = SimpleNamespace(
            id=3, subject_id=2, name="Shortest Paths"
        )
        service.topic_repo = MagicMock()
        service.topic_repo.get_topics_by_chapter_id.return_value = [
            SimpleNamespace(id=4, chapter_id=3, name="Dijkstra")
        ]
        service.content_repo = MagicMock()
        service.content_repo.get_content_by_topic_id.return_value = SimpleNamespace(
            topic_id=4, content="Greedy relaxation with a **priority queue**."
        )

        md_body, md_type, md_name = service.export_course(1, fmt="markdown")
        self.assertEqual(md_type, "text/markdown; charset=utf-8")
        self.assertEqual(md_name, "algorithms-101.md")
        self.assertIn("Dijkstra", md_body)

        html_body, html_type, html_name = service.export_chapter(1, 2, 3, fmt="html")
        self.assertEqual(html_type, "text/html; charset=utf-8")
        self.assertEqual(html_name, "shortest-paths.html")
        self.assertIn("<!DOCTYPE html>", html_body)
        self.assertIn("<strong>priority queue</strong>", html_body)

        with self.assertRaises(ValueError):
            service.export_course(1, fmt="pdf")


if __name__ == "__main__":
    unittest.main()
