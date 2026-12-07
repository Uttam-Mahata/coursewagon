import json
import subprocess
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

if "dotenv" not in sys.modules:
    _dotenv_stub = types.ModuleType("dotenv")
    _dotenv_stub.load_dotenv = lambda *args, **kwargs: None
    sys.modules["dotenv"] = _dotenv_stub

if "requests" not in sys.modules:
    _req_stub = types.ModuleType("requests")
    _req_stub.post = MagicMock()
    sys.modules["requests"] = _req_stub

for _mod_name in (
    "google",
    "google.adk",
    "google.adk.agents",
    "google.adk.runners",
    "google.adk.sessions",
    "google.genai",
    "google.genai.types",
):
    if _mod_name not in sys.modules:
        sys.modules[_mod_name] = types.ModuleType(_mod_name)

sys.modules["google.adk.agents"].LlmAgent = MagicMock()
sys.modules["google.adk.agents"].SequentialAgent = MagicMock()
sys.modules["google.adk.runners"].Runner = MagicMock()
sys.modules["google.adk.sessions"].InMemorySessionService = MagicMock()
sys.modules["google.genai.types"].GenerateContentConfig = MagicMock()
sys.modules["google.genai.types"].Content = MagicMock()
sys.modules["google.genai.types"].Part = MagicMock()

if "nest_asyncio" not in sys.modules:
    _nest_stub = types.ModuleType("nest_asyncio")
    _nest_stub.apply = lambda *args, **kwargs: None
    sys.modules["nest_asyncio"] = _nest_stub

import utils.async_helper  # noqa: E402,F401

from config import Config
from utils.llm_provider import (
    AgyCLIProvider,
    GeminiADKProvider,
    LLMProviderFactory,
    set_current_llm_provider,
)


class _DummySchema:
    @staticmethod
    def model_json_schema():
        return {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "description": {"type": "string"},
            },
            "required": ["name", "description"],
        }


class TestLLMProviderFactory(unittest.TestCase):
    def test_factory_returns_gemini_and_agy(self):
        gemini = LLMProviderFactory.get_provider("gemini", api_key="test-key")
        self.assertIsInstance(gemini, GeminiADKProvider)
        self.assertEqual(gemini.api_key, "test-key")

        agy = LLMProviderFactory.get_provider("agy")
        self.assertIsInstance(agy, AgyCLIProvider)

    def test_factory_uses_config_default(self):
        set_current_llm_provider(None)
        with patch.object(Config, "LLM_PROVIDER", "agy"):
            provider = LLMProviderFactory.get_provider()
            self.assertIsInstance(provider, AgyCLIProvider)

    def test_factory_uses_context_override(self):
        with patch.object(Config, "LLM_PROVIDER", "gemini"):
            set_current_llm_provider("agy")
            try:
                self.assertIsInstance(LLMProviderFactory.get_provider(), AgyCLIProvider)
            finally:
                set_current_llm_provider(None)

    def test_factory_rejects_unknown_provider(self):
        with self.assertRaises(ValueError):
            LLMProviderFactory.get_provider("unknown-provider")


class TestAgyCLIProvider(unittest.TestCase):
    @patch("utils.llm_provider.subprocess.run")
    def test_generate_structured_invokes_headless_agy_with_schema(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=["agy"],
            returncode=0,
            stdout=json.dumps({
                "status": "SUCCESS",
                "response": json.dumps({"name": "Python 101", "description": "Intro"}),
            }),
            stderr="",
        )

        provider = AgyCLIProvider(agy_bin="/usr/local/bin/agy", model="gemini-2.5-flash", timeout_seconds=60)
        result = provider.generate_structured(
            prompt="Create a course",
            instruction="You are a designer.",
            output_schema=_DummySchema,
        )

        self.assertEqual(json.loads(result), {"name": "Python 101", "description": "Intro"})
        cmd = mock_run.call_args.args[0]
        self.assertEqual(cmd[0], "/usr/local/bin/agy")
        self.assertIn("--dangerously-skip-permissions", cmd)
        self.assertIn("--disable-slash-commands", cmd)
        self.assertIn("--output-format", cmd)
        self.assertIn("json", cmd)
        self.assertIn("--model", cmd)
        self.assertIn("gemini-2.5-flash", cmd)
        self.assertIn("--json-schema", cmd)

    @patch("utils.llm_provider.subprocess.run")
    def test_generate_content_returns_markdown(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=["agy"],
            returncode=0,
            stdout=json.dumps({"status": "SUCCESS", "response": "# Lesson\nContent"}),
            stderr="",
        )

        provider = AgyCLIProvider(agy_bin="agy", model="")
        result = provider.generate_content({
            "course_name": "CS",
            "subject_name": "Algorithms",
            "chapter_name": "Sorting",
            "topic_name": "Merge Sort",
            "topic_id": 1,
        })

        self.assertEqual(result, "# Lesson\nContent")
        cmd = mock_run.call_args.args[0]
        self.assertNotIn("--json-schema", cmd)
        self.assertNotIn("--model", cmd)

    @patch("utils.llm_provider.subprocess.run")
    def test_non_zero_exit_raises_runtime_error(self, mock_run):
        mock_run.return_value = subprocess.CompletedProcess(
            args=["agy"],
            returncode=1,
            stdout="",
            stderr="auth error",
        )
        provider = AgyCLIProvider(agy_bin="agy")
        with self.assertRaises(RuntimeError):
            provider.generate_content({"topic_name": "X"})

    @patch("utils.llm_provider.subprocess.run")
    def test_generate_image_reads_saved_file(self, mock_run):
        def _fake_run(cmd, **kwargs):
            add_dir_idx = cmd.index("--add-dir")
            tmp_dir = cmd[add_dir_idx + 1]
            with open(f"{tmp_dir}/course_Python.png", "wb") as f:
                f.write(b"\x89PNG\r\n\x1a\nfake")
            return subprocess.CompletedProcess(
                args=cmd,
                returncode=0,
                stdout=json.dumps({"status": "SUCCESS", "response": f"{tmp_dir}/course_Python.png"}),
                stderr="",
            )

        mock_run.side_effect = _fake_run
        with patch.object(Config, "LLM_PROVIDER", "agy"):
            generator = LLMProviderFactory.get_image_generator()
            img_bytes = generator.generate_course_image("Python", "Learn Python")

        self.assertEqual(img_bytes, b"\x89PNG\r\n\x1a\nfake")
        cmd = mock_run.call_args.args[0]
        self.assertIn("--add-dir", cmd)
        self.assertIn("--dangerously-skip-permissions", cmd)

    @patch("utils.llm_provider.requests.post")
    def test_remote_runner_structured_and_image(self, mock_post):
        import base64

        mock_post.side_effect = [
            MagicMock(
                status_code=200,
                json=lambda: {
                    "status": "SUCCESS",
                    "response": {"name": "Go 101", "description": "Intro"},
                },
            ),
            MagicMock(
                status_code=200,
                json=lambda: {
                    "status": "SUCCESS",
                    "image_b64": base64.b64encode(b"pngbytes").decode("ascii"),
                },
            ),
        ]

        provider = AgyCLIProvider(
            runner_url="http://100.117.201.65:8787",
            runner_token="secret-tok",
        )
        structured = provider.generate_structured(
            prompt="Create Go course",
            instruction="Design",
            output_schema=_DummySchema,
        )
        self.assertEqual(json.loads(structured), {"name": "Go 101", "description": "Intro"})
        img = provider.generate_image("Course cover", prefix="go")
        self.assertEqual(img, b"pngbytes")
        self.assertEqual(
            mock_post.call_args_list[0].kwargs["headers"]["Authorization"],
            "Bearer secret-tok",
        )


class TestGeminiADKProvider(unittest.TestCase):
    @patch("utils.async_helper.run_agent_with_prompt", return_value='{"name":"A","description":"B"}')
    def test_generate_structured_delegates_to_agent_factory(self, mock_runner):
        fake_agent = MagicMock()
        factory = MagicMock(return_value=fake_agent)

        provider = GeminiADKProvider(api_key="user-key")
        result = provider.generate_structured(
            prompt="Create",
            instruction="Instruct",
            output_schema=_DummySchema,
            agent_factory=factory,
        )

        factory.assert_called_once_with(api_key="user-key")
        mock_runner.assert_called_once_with(fake_agent, "Create")
        self.assertEqual(result, '{"name":"A","description":"B"}')


if __name__ == "__main__":
    unittest.main()
