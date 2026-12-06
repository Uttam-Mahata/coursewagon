import sys
import types
import unittest
from unittest.mock import MagicMock, patch

if "dotenv" not in sys.modules:
    _dotenv_stub = types.ModuleType("dotenv")
    _dotenv_stub.load_dotenv = lambda *args, **kwargs: None
    sys.modules["dotenv"] = _dotenv_stub

for _mod_name in ("requests", "fastapi", "fastapi.responses", "sqlalchemy", "sqlalchemy.orm"):
    if _mod_name not in sys.modules:
        sys.modules[_mod_name] = types.ModuleType(_mod_name)

sys.modules["fastapi"].APIRouter = MagicMock
sys.modules["fastapi"].Depends = MagicMock
sys.modules["fastapi"].HTTPException = Exception
sys.modules["fastapi.responses"].RedirectResponse = MagicMock
sys.modules["sqlalchemy.orm"].Session = MagicMock

if "extensions" not in sys.modules:
    _ext = types.ModuleType("extensions")
    _ext.get_db = MagicMock
    sys.modules["extensions"] = _ext

if "routes.auth_routes" not in sys.modules:
    _ar = types.ModuleType("routes.auth_routes")
    _ar.get_auth_service = MagicMock
    _ar.set_auth_cookies = MagicMock
    sys.modules["routes.auth_routes"] = _ar

if "services.auth_service" not in sys.modules:
    _as = types.ModuleType("services.auth_service")
    _as.AuthService = MagicMock
    sys.modules["services.auth_service"] = _as

from routes.oauth_routes import (  # noqa: E402
    _create_signed_state,
    _sanitize_return_url,
    _verify_signed_state,
)


class TestOAuthStateHelpers(unittest.TestCase):
    def test_state_round_trip(self):
        state = _create_signed_state("/courses")
        payload = _verify_signed_state(state)
        self.assertEqual(payload["return_url"], "/courses")

    def test_tampered_state_rejected(self):
        state = _create_signed_state("/home")
        b64, sig = state.rsplit(".", 1)
        bad_sig = ("0" if sig[0] != "0" else "1") + sig[1:]
        with self.assertRaises(ValueError):
            _verify_signed_state(f"{b64}.{bad_sig}")

    def test_expired_state_rejected(self):
        with patch("routes.oauth_routes.time.time", return_value=1000):
            state = _create_signed_state("/home")
        with patch("routes.oauth_routes.time.time", return_value=2000):
            with self.assertRaises(ValueError):
                _verify_signed_state(state)

    def test_sanitize_return_url_blocks_open_redirect(self):
        self.assertEqual(_sanitize_return_url("https://evil.com"), "/home")
        self.assertEqual(_sanitize_return_url("//evil.com"), "/home")
        self.assertEqual(_sanitize_return_url("/dashboard"), "/dashboard")


if __name__ == "__main__":
    unittest.main()
