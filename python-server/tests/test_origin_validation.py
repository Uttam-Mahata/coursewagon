"""
Tests for origin validation middleware and production router gating.
"""
import ast
import os
import sys
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

# Provide lightweight stubs when FastAPI/Starlette are not installed in the test venv.
if "fastapi" not in sys.modules:
    _fastapi = types.ModuleType("fastapi")
    _fastapi.Request = object
    _fastapi.HTTPException = Exception
    sys.modules["fastapi"] = _fastapi

if "fastapi.responses" not in sys.modules:
    _fastapi_responses = types.ModuleType("fastapi.responses")

    class _StubJSONResponse:
        def __init__(self, status_code: int, content: dict):
            self.status_code = status_code
            self.content = content

        def json(self):
            return self.content

    _fastapi_responses.JSONResponse = _StubJSONResponse
    sys.modules["fastapi.responses"] = _fastapi_responses

if "starlette.middleware.base" not in sys.modules:
    if "starlette" not in sys.modules:
        sys.modules["starlette"] = types.ModuleType("starlette")
    if "starlette.middleware" not in sys.modules:
        sys.modules["starlette.middleware"] = types.ModuleType("starlette.middleware")
    _starlette_base = types.ModuleType("starlette.middleware.base")

    class _StubBaseHTTPMiddleware:
        def __init__(self, app):
            self.app = app

    _starlette_base.BaseHTTPMiddleware = _StubBaseHTTPMiddleware
    sys.modules["starlette.middleware.base"] = _starlette_base

from middleware.origin_validation_middleware import OriginValidationMiddleware  # noqa: E402


ALLOWED_ORIGINS = [
    "http://localhost:4200",
    "https://coursewagon.gradientgeeks.com",
    "https://coursewagon.web.app",
]


def _make_request(method: str, path: str, headers=None, cookies=None):
    return SimpleNamespace(
        method=method,
        url=SimpleNamespace(path=path),
        headers=headers or {},
        cookies=cookies or {},
    )


async def _ok_call_next(_request):
    return SimpleNamespace(status_code=200, content={"ok": True})


class TestOriginValidationMiddleware(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.middleware = OriginValidationMiddleware(app=None, allowed_origins=ALLOWED_ORIGINS)

    async def test_health_endpoint_no_origin_required(self):
        req = _make_request("GET", "/health")
        resp = await self.middleware.dispatch(req, _ok_call_next)
        self.assertEqual(resp.status_code, 200)

    async def test_options_preflight_no_origin_required(self):
        req = _make_request("OPTIONS", "/api/courses")
        resp = await self.middleware.dispatch(req, _ok_call_next)
        self.assertEqual(resp.status_code, 200)

    async def test_docs_blocked_in_production_and_allowed_in_dev(self):
        for path in ("/docs", "/redoc", "/openapi.json"):
            with patch.dict(os.environ, {"ENVIRONMENT": "production"}):
                resp = await self.middleware.dispatch(_make_request("GET", path), _ok_call_next)
                self.assertEqual(resp.status_code, 403)
            with patch.dict(os.environ, {"ENVIRONMENT": "development"}):
                resp = await self.middleware.dispatch(_make_request("GET", path), _ok_call_next)
                self.assertEqual(resp.status_code, 200)

    async def test_public_api_without_valid_origin_blocked(self):
        req = _make_request("GET", "/api/courses", headers={})
        resp = await self.middleware.dispatch(req, _ok_call_next)
        self.assertEqual(resp.status_code, 403)

    async def test_public_api_with_exact_valid_origin_allowed(self):
        for origin in ALLOWED_ORIGINS:
            req = _make_request("GET", "/api/courses", headers={"Origin": origin})
            resp = await self.middleware.dispatch(req, _ok_call_next)
            self.assertEqual(resp.status_code, 200)

    async def test_public_api_with_valid_referer_allowed(self):
        req = _make_request("GET", "/api/courses", headers={"Referer": "http://localhost:4200/courses"})
        resp = await self.middleware.dispatch(req, _ok_call_next)
        self.assertEqual(resp.status_code, 200)

    async def test_substring_origin_spoofing_blocked(self):
        spoofed_origins = [
            "https://coursewagon.web.app.evil.com",
            "http://localhost:4200.attacker.com",
            "https://coursewagon.web.app@evil.com",
            "https://malicious-site.com",
            "null",
        ]
        for origin in spoofed_origins:
            req = _make_request("GET", "/api/courses", headers={"Origin": origin})
            resp = await self.middleware.dispatch(req, _ok_call_next)
            self.assertEqual(resp.status_code, 403, f"Expected 403 for spoofed origin {origin}")

    async def test_cookie_authenticated_state_changing_requires_valid_origin(self):
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            # Missing Origin/Referer -> 403
            req_missing = _make_request(method, "/api/courses", cookies={"access_token": "cookie_jwt"})
            resp_missing = await self.middleware.dispatch(req_missing, _ok_call_next)
            self.assertEqual(resp_missing.status_code, 403, f"{method} without origin should be 403")

            # Spoofed substring Origin -> 403
            req_spoofed = _make_request(
                method,
                "/api/courses",
                headers={"Origin": "https://coursewagon.web.app.evil.com"},
                cookies={"access_token": "cookie_jwt"},
            )
            resp_spoofed = await self.middleware.dispatch(req_spoofed, _ok_call_next)
            self.assertEqual(resp_spoofed.status_code, 403, f"{method} with spoofed origin should be 403")

            # Valid Origin -> allowed
            req_valid = _make_request(
                method,
                "/api/courses",
                headers={"Origin": "https://coursewagon.web.app"},
                cookies={"access_token": "cookie_jwt"},
            )
            resp_valid = await self.middleware.dispatch(req_valid, _ok_call_next)
            self.assertEqual(resp_valid.status_code, 200, f"{method} with valid origin should be 200")

            # Valid Referer -> allowed
            req_ref = _make_request(
                method,
                "/api/courses",
                headers={"Referer": "https://coursewagon.web.app/dashboard"},
                cookies={"access_token": "cookie_jwt"},
            )
            resp_ref = await self.middleware.dispatch(req_ref, _ok_call_next)
            self.assertEqual(resp_ref.status_code, 200, f"{method} with valid referer should be 200")

    async def test_cookie_authenticated_get_bypasses_origin_check(self):
        req = _make_request("GET", "/api/courses/my-courses", cookies={"access_token": "cookie_jwt"})
        resp = await self.middleware.dispatch(req, _ok_call_next)
        self.assertEqual(resp.status_code, 200)

    async def test_bearer_authenticated_requests_bypass_origin_check(self):
        for method in ("GET", "POST", "PUT", "PATCH", "DELETE"):
            req = _make_request(
                method,
                "/api/courses/my-courses",
                headers={"Authorization": "Bearer fake_token_for_testing"},
            )
            resp = await self.middleware.dispatch(req, _ok_call_next)
            self.assertEqual(resp.status_code, 200)


class TestAppProductionRouterGating(unittest.TestCase):
    def test_test_auth_router_gated_behind_not_is_production(self):
        app_path = Path(__file__).resolve().parent.parent / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))

        gated = False
        unguarded = False

        def _is_include_test_auth(node: ast.AST) -> bool:
            if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Call):
                return False
            call = node.value
            if not isinstance(call.func, ast.Attribute) or call.func.attr != "include_router":
                return False
            return any(isinstance(arg, ast.Name) and arg.id == "test_auth_router" for arg in call.args)

        def _is_not_is_production(test_node: ast.AST) -> bool:
            return (
                isinstance(test_node, ast.UnaryOp)
                and isinstance(test_node.op, ast.Not)
                and isinstance(test_node.operand, ast.Name)
                and test_node.operand.id == "IS_PRODUCTION"
            )

        for stmt in tree.body:
            if _is_include_test_auth(stmt):
                unguarded = True
            elif isinstance(stmt, ast.If) and _is_not_is_production(stmt.test):
                if any(_is_include_test_auth(inner) for inner in stmt.body):
                    gated = True

        self.assertFalse(unguarded, "test_auth_router must not be included unconditionally")
        self.assertTrue(gated, "test_auth_router must be gated behind `if not IS_PRODUCTION:`")


if __name__ == "__main__":
    unittest.main()
