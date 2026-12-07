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
    _req_stub.get = MagicMock()
    _req_stub.post = MagicMock()
    _req_stub.head = MagicMock()
    sys.modules["requests"] = _req_stub
else:
    if not hasattr(sys.modules["requests"], "get"):
        sys.modules["requests"].get = MagicMock()
    if not hasattr(sys.modules["requests"], "head"):
        sys.modules["requests"].head = MagicMock()

from utils.diagram_helper import resolve_diagram_placeholders  # noqa: E402


class TestDiagramHelper(unittest.TestCase):
    def test_noop_when_no_diagram_placeholders(self):
        md = "# Physics\n\n$$E = mc^2$$"
        self.assertEqual(resolve_diagram_placeholders(md, course_id=1, topic_id=2), md)

    @patch("utils.diagram_helper.LLMProviderFactory.get_provider")
    @patch("utils.diagram_helper._search_wikimedia_diagram")
    def test_wikimedia_svg_used_first_and_skips_ai(self, mock_wiki, mock_get_provider):
        mock_wiki.return_value = (b"<svg>cell</svg>", "svg", "image/svg+xml")
        storage_mod = types.ModuleType("utils.unified_storage_helper")
        storage_mod.storage_helper = MagicMock()
        storage_mod.storage_helper.upload_file.return_value = "https://oci.example/plant-cell.svg"

        md = "Intro\n![Plant cell cross-section](diagram://plant-cell)\nEnd"
        with patch.dict(sys.modules, {"utils.unified_storage_helper": storage_mod}):
            out = resolve_diagram_placeholders(md, course_id=3, topic_id=7)

        self.assertIn("![Plant cell cross-section](https://oci.example/plant-cell.svg)", out)
        storage_mod.storage_helper.upload_file.assert_called_once_with(
            b"<svg>cell</svg>",
            "courses/3/topics/7/diagrams/1_plant-cell.svg",
            content_type="image/svg+xml",
        )
        mock_get_provider.assert_not_called()

    @patch("utils.diagram_helper.LLMProviderFactory.get_provider")
    @patch("utils.diagram_helper._search_wikimedia_diagram", return_value=None)
    def test_ai_fallback_used_when_wikimedia_has_no_match(self, _mock_wiki, mock_get_provider):
        fake_provider = MagicMock()
        fake_provider.generate_image.return_value = b"png-bytes"
        mock_get_provider.return_value = fake_provider

        storage_mod = types.ModuleType("utils.unified_storage_helper")
        storage_mod.storage_helper = MagicMock()
        storage_mod.storage_helper.upload_image.return_value = "https://oci.example/custom.png"

        md = "![Custom synapse](diagram://custom-synapse)"
        with patch.dict(sys.modules, {"utils.unified_storage_helper": storage_mod}):
            out = resolve_diagram_placeholders(md, course_id=3, topic_id=7, provider_name="agy")

        self.assertEqual(out, "![Custom synapse](https://oci.example/custom.png)")
        mock_get_provider.assert_called_once_with(provider_name="agy", api_key=None)
        fake_provider.generate_image.assert_called_once()
        storage_mod.storage_helper.upload_image.assert_called_once_with(
            b"png-bytes", "courses/3/topics/7/diagrams/1_custom-synapse"
        )

    @patch("utils.diagram_helper.LLMProviderFactory.get_provider")
    @patch("utils.diagram_helper._search_wikimedia_diagram", return_value=None)
    def test_max_diagrams_cap_and_clean_fallback(self, _mock_wiki, mock_get_provider):
        fake_provider = MagicMock()
        fake_provider.generate_image.return_value = None
        mock_get_provider.return_value = fake_provider

        storage_mod = types.ModuleType("utils.unified_storage_helper")
        storage_mod.storage_helper = MagicMock()

        md = (
            "![D1](diagram://d1)\n"
            "![D2](diagram://d2)\n"
        )
        with patch.dict(sys.modules, {"utils.unified_storage_helper": storage_mod}):
            out = resolve_diagram_placeholders(md, course_id=1, topic_id=1, max_diagrams=1)

        self.assertEqual(out, "> *Diagram: D1*\n> *Diagram: D2*\n")
        self.assertEqual(fake_provider.generate_image.call_count, 1)


if __name__ == "__main__":
    unittest.main()
