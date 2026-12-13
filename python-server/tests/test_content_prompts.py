import sys
import types
import unittest

if "dotenv" not in sys.modules:
    _dotenv_stub = types.ModuleType("dotenv")
    _dotenv_stub.load_dotenv = lambda *args, **kwargs: None
    sys.modules["dotenv"] = _dotenv_stub

if "requests" not in sys.modules:
    _req_stub = types.ModuleType("requests")
    _req_stub.get = lambda *args, **kwargs: None
    _req_stub.post = lambda *args, **kwargs: None
    sys.modules["requests"] = _req_stub

if "google.adk.agents" not in sys.modules:
    _google = sys.modules.setdefault("google", types.ModuleType("google"))
    _adk = types.ModuleType("google.adk")
    _adk_agents = types.ModuleType("google.adk.agents")
    _adk_agents.LlmAgent = object
    _adk_agents.SequentialAgent = object
    _adk.agents = _adk_agents
    _genai = types.ModuleType("google.genai")
    _genai.Client = object
    _genai_types = types.ModuleType("google.genai.types")
    _genai_types.GenerateContentConfig = object
    _genai.types = _genai_types
    _google.adk = _adk
    _google.genai = _genai
    sys.modules["google.adk"] = _adk
    sys.modules["google.adk.agents"] = _adk_agents
    sys.modules["google.genai"] = _genai
    sys.modules["google.genai.types"] = _genai_types

from agents.content_agents import (  # noqa: E402
    OUTLINER_INSTRUCTION,
    REVIEWER_INSTRUCTION,
    WRITER_INSTRUCTION,
)
from utils.llm_provider import _build_content_prompt  # noqa: E402


class TestContentPrompts(unittest.TestCase):
    def test_prompts_restrict_math_to_quantitative_subjects(self):
        self.assertIn("non-quantitative", OUTLINER_INSTRUCTION.lower())
        self.assertIn("never fabricate math equations", WRITER_INSTRUCTION.lower())
        self.assertIn("literature", WRITER_INSTRUCTION.lower())
        self.assertIn("do not add latex formulas", WRITER_INSTRUCTION.lower())
        self.assertIn("strip any unnecessary or artificial mathematical formulas", REVIEWER_INSTRUCTION.lower())

    def test_prompts_specify_mermaid_quoting_and_pre_tags(self):
        self.assertIn('<pre class="mermaid">', WRITER_INSTRUCTION)
        self.assertIn("quote node labels", WRITER_INSTRUCTION.lower())
        self.assertIn("2-4 word hyphenated", WRITER_INSTRUCTION.lower())
        self.assertIn('<pre class="mermaid">', REVIEWER_INSTRUCTION)

    def test_build_content_prompt_includes_metadata(self):
        prompt = _build_content_prompt(
            {
                "course_name": "World Literature",
                "subject_name": "English Literature",
                "chapter_name": "Shakespearean Tragedy",
                "topic_name": "Hamlet Act I",
                "topic_id": 42,
            }
        )
        self.assertIn("Course: World Literature", prompt)
        self.assertIn("Subject: English Literature", prompt)
        self.assertIn("Chapter: Shakespearean Tragedy", prompt)
        self.assertIn("Topic: Hamlet Act I", prompt)
        self.assertIn("Topic ID: 42", prompt)


if __name__ == "__main__":
    unittest.main()
