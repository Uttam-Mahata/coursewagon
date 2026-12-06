import socket
import sys
import types
import unittest
from unittest.mock import MagicMock, patch


class _FakeHTTPException(Exception):
    def __init__(self, status_code: int, detail: str = ""):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _import_utility_routes():
    added = []
    stubs = {}

    if "dotenv" not in sys.modules:
        dotenv_mod = types.ModuleType("dotenv")
        dotenv_mod.load_dotenv = lambda *args, **kwargs: None
        stubs["dotenv"] = dotenv_mod

    if "fastapi" not in sys.modules:
        fastapi_mod = types.ModuleType("fastapi")
        fastapi_mod.APIRouter = lambda *args, **kwargs: MagicMock(
            get=lambda *a, **kw: (lambda fn: fn)
        )
        fastapi_mod.HTTPException = _FakeHTTPException
        fastapi_mod.Query = lambda default=None, **kwargs: default
        fastapi_mod.Request = MagicMock
        fastapi_mod.Response = MagicMock
        stubs["fastapi"] = fastapi_mod

    if "fastapi.responses" not in sys.modules:
        resp_mod = types.ModuleType("fastapi.responses")
        resp_mod.StreamingResponse = lambda content, status_code=200, media_type=None: {
            "content": content,
            "status_code": status_code,
            "media_type": media_type,
        }
        resp_mod.JSONResponse = MagicMock
        stubs["fastapi.responses"] = resp_mod

    if "requests" not in sys.modules:
        req_mod = types.ModuleType("requests")
        req_mod.get = MagicMock()
        req_mod.head = MagicMock()
        stubs["requests"] = req_mod

    if "PIL" not in sys.modules:
        pil_mod = types.ModuleType("PIL")
        pil_mod.Image = MagicMock()
        stubs["PIL"] = pil_mod

    if "google" not in sys.modules:
        stubs["google"] = types.ModuleType("google")
    if "google.genai" not in sys.modules:
        genai_mod = types.ModuleType("google.genai")
        genai_mod.Client = MagicMock()
        stubs["google.genai"] = genai_mod
        if "google" in stubs:
            stubs["google"].genai = genai_mod
    if "google.genai.types" not in sys.modules:
        types_mod = types.ModuleType("google.genai.types")
        types_mod.GenerateContentConfig = MagicMock()
        stubs["google.genai.types"] = types_mod

    if "utils.rate_limiter" not in sys.modules:
        rl_mod = types.ModuleType("utils.rate_limiter")
        rl_mod.limiter = MagicMock()
        rl_mod.limiter.limit = lambda *args, **kwargs: (lambda fn: fn)
        rl_mod.get_utility_rate_limit = lambda name: "60/minute"
        stubs["utils.rate_limiter"] = rl_mod

    for name, mod in stubs.items():
        sys.modules[name] = mod
        added.append(name)

    try:
        from fastapi import HTTPException as http_exc_cls
        from routes import utility_routes as mod
        return mod, http_exc_cls
    finally:
        for name in added:
            sys.modules.pop(name, None)


utility_routes, HTTPException = _import_utility_routes()


def _addrinfo(ip: str):
    family = socket.AF_INET6 if ":" in ip else socket.AF_INET
    return [(family, socket.SOCK_STREAM, 6, "", (ip, 0))]


class TestSSRFGuard(unittest.TestCase):
    def test_rejects_non_https_schemes(self):
        for bad_url in (
            "",
            "   ",
            "http://example.com/image.png",
            "file:///etc/passwd",
            "ftp://example.com/image.png",
            "javascript:alert(1)",
            "https://user:pass@example.com/image.png",
            "https:///missing-host.png",
        ):
            with self.subTest(url=bad_url):
                with self.assertRaises(HTTPException) as ctx:
                    utility_routes._validate_image_url(bad_url)
                self.assertEqual(ctx.exception.status_code, 400)

    def test_rejects_disallowed_ip_ranges(self):
        disallowed_ips = [
            "127.0.0.1",           # loopback v4
            "::1",                 # loopback v6
            "10.0.0.1",            # private RFC1918
            "172.16.0.1",          # private RFC1918
            "192.168.1.1",         # private RFC1918
            "fc00::1",             # unique local v6
            "169.254.169.254",     # link-local / cloud metadata
            "fe80::1",             # link-local v6
            "100.64.0.1",          # CGNAT start
            "100.127.255.254",     # CGNAT end
            "240.0.0.1",           # reserved
            "0.0.0.0",             # unspecified
            "224.0.0.1",           # multicast v4
            "ff02::1",             # multicast v6
            "::ffff:127.0.0.1",    # IPv4-mapped loopback
            "::ffff:169.254.169.254",  # IPv4-mapped metadata
        ]
        for ip in disallowed_ips:
            with self.subTest(ip=ip):
                self.assertFalse(utility_routes._is_safe_ip(ip))
                with patch("routes.utility_routes.socket.getaddrinfo", return_value=_addrinfo(ip)):
                    with self.assertRaises(HTTPException) as ctx:
                        utility_routes._validate_image_url("https://images.example.com/a.png")
                    self.assertEqual(ctx.exception.status_code, 400)

    def test_rejects_mixed_public_and_private_dns_results(self):
        mixed = _addrinfo("93.184.216.34") + _addrinfo("10.0.0.5")
        with patch("routes.utility_routes.socket.getaddrinfo", return_value=mixed):
            with self.assertRaises(HTTPException) as ctx:
                utility_routes._validate_image_url("https://dual.example.com/a.png")
            self.assertEqual(ctx.exception.status_code, 400)

    def test_rejects_unresolvable_hostname(self):
        with patch("routes.utility_routes.socket.getaddrinfo", side_effect=socket.gaierror("fail")):
            with self.assertRaises(HTTPException) as ctx:
                utility_routes._validate_image_url("https://nonexistent.invalid/a.png")
            self.assertEqual(ctx.exception.status_code, 400)

    def test_allows_public_https_url(self):
        url = "https://objectstorage.us-ashburn-1.oraclecloud.com/n/ns/b/bucket/o/img.png"
        with patch("routes.utility_routes.socket.getaddrinfo", return_value=_addrinfo("134.70.12.1")):
            self.assertEqual(utility_routes._validate_image_url(url), url)

    def test_proxy_image_blocks_ssrf_before_request(self):
        with patch("routes.utility_routes.requests.get") as mock_get, patch(
            "routes.utility_routes.socket.getaddrinfo", return_value=_addrinfo("169.254.169.254")
        ):
            with self.assertRaises(HTTPException) as ctx:
                utility_routes.proxy_image(
                    MagicMock(), MagicMock(), url="https://169.254.169.254/latest/meta-data/"
                )
            self.assertEqual(ctx.exception.status_code, 400)
            mock_get.assert_not_called()

    def test_proxy_image_disables_redirects_and_hides_internal_500_details(self):
        with patch(
            "routes.utility_routes.socket.getaddrinfo", return_value=_addrinfo("93.184.216.34")
        ), patch(
            "routes.utility_routes.requests.get",
            side_effect=RuntimeError("sensitive internal socket detail"),
        ) as mock_get:
            with self.assertRaises(HTTPException) as ctx:
                utility_routes.proxy_image(
                    MagicMock(), MagicMock(), url="https://example.com/img.png"
                )
            self.assertEqual(ctx.exception.status_code, 500)
            self.assertEqual(ctx.exception.detail, "Failed to proxy image")
            self.assertNotIn("sensitive internal", ctx.exception.detail)
            mock_get.assert_called_once_with(
                "https://example.com/img.png",
                stream=True,
                timeout=5,
                allow_redirects=False,
            )

    def test_check_image_blocks_ssrf_and_hides_internal_error_details(self):
        with patch("routes.utility_routes.requests.head") as mock_head:
            with self.assertRaises(HTTPException) as ctx:
                utility_routes.check_image(
                    MagicMock(), MagicMock(), url="http://127.0.0.1:8000/secret"
                )
            self.assertEqual(ctx.exception.status_code, 400)
            mock_head.assert_not_called()

        with patch(
            "routes.utility_routes.socket.getaddrinfo", return_value=_addrinfo("93.184.216.34")
        ), patch(
            "routes.utility_routes.requests.head",
            side_effect=RuntimeError("internal stack trace"),
        ) as mock_head:
            result = utility_routes.check_image(
                MagicMock(), MagicMock(), url="https://example.com/img.png"
            )
            self.assertFalse(result["accessible"])
            self.assertEqual(result["error"], "Failed to check image")
            mock_head.assert_called_once_with(
                "https://example.com/img.png",
                timeout=5,
                allow_redirects=False,
            )

    def test_generate_direct_image_hides_internal_500_details(self):
        with patch.dict("os.environ", {"API_KEY": "test-key"}), patch(
            "routes.utility_routes.genai.Client",
            side_effect=RuntimeError("internal api secret error"),
        ):
            with self.assertRaises(HTTPException) as ctx:
                utility_routes.generate_direct_image(MagicMock(), MagicMock(), prompt="cat")
            self.assertEqual(ctx.exception.status_code, 500)
            self.assertEqual(ctx.exception.detail, "Failed to generate image")


if __name__ == "__main__":
    unittest.main()
