import sys
import types
import unittest
from unittest.mock import MagicMock, patch

if "dotenv" not in sys.modules:
    _dotenv_stub = types.ModuleType("dotenv")
    _dotenv_stub.load_dotenv = lambda *args, **kwargs: None
    sys.modules["dotenv"] = _dotenv_stub

for _mod in ("sqlalchemy", "sqlalchemy.orm", "requests"):
    if _mod not in sys.modules:
        sys.modules[_mod] = types.ModuleType(_mod)
sys.modules["sqlalchemy.orm"].Session = MagicMock
if not hasattr(sys.modules["requests"], "post"):
    sys.modules["requests"].post = MagicMock()

for _mod in (
    "utils.unified_storage_helper",
    "repositories.course_repo",
    "repositories.subject_repo",
    "extensions",
    "utils.cache_helper",
):
    if _mod not in sys.modules:
        sys.modules[_mod] = types.ModuleType(_mod)

sys.modules["utils.unified_storage_helper"].storage_helper = MagicMock()
sys.modules["repositories.course_repo"].CourseRepository = MagicMock()
sys.modules["repositories.subject_repo"].SubjectRepository = MagicMock()
sys.modules["extensions"].SessionLocal = MagicMock
sys.modules["extensions"].get_db = MagicMock
sys.modules["utils.cache_helper"].invalidate_cache = MagicMock()

from services.image_service import (  # noqa: E402
    _run_background_cover_image,
    queue_course_cover_image,
    queue_subject_cover_image,
)


class TestBackgroundImageQueue(unittest.TestCase):
    def test_run_background_cover_image_commits_and_invalidates_cache(self):
        fake_db = MagicMock()
        mock_storage = sys.modules["utils.unified_storage_helper"].storage_helper
        mock_storage.upload_image.return_value = "https://cdn.example/cover.png"
        save_fn = MagicMock()
        mock_invalidate = sys.modules["utils.cache_helper"].invalidate_cache
        mock_invalidate.reset_mock()

        with patch.object(sys.modules["extensions"], "SessionLocal", return_value=fake_db):
            _run_background_cover_image(
                generate_fn=lambda: b"pngdata",
                storage_path="courses/1/cover",
                save_url_fn=save_fn,
                cache_keys=["courses:all", "course:1"],
                label="course:1",
            )

        mock_storage.upload_image.assert_called_once_with(b"pngdata", "courses/1/cover")
        save_fn.assert_called_once_with(fake_db, "https://cdn.example/cover.png")
        fake_db.commit.assert_called_once()
        fake_db.close.assert_called_once()
        self.assertEqual(mock_invalidate.call_count, 2)

    @patch("services.background_task_service.background_task_service.run_in_background")
    def test_queue_helpers_submit_background_tasks(self, mock_submit):
        queue_course_cover_image(course_id=1, course_name="Python", course_description="Desc", user_id=2)
        queue_subject_cover_image(course_id=1, subject_id=3, subject_name="Loops", course_name="Python")
        self.assertEqual(mock_submit.call_count, 2)


if __name__ == "__main__":
    unittest.main()
