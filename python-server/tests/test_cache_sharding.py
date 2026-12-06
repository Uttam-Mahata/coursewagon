import os
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

if "dotenv" not in sys.modules:
    _dotenv_stub = types.ModuleType("dotenv")
    _dotenv_stub.load_dotenv = lambda *args, **kwargs: None
    sys.modules["dotenv"] = _dotenv_stub

from utils.cache_helper import CacheHelper  # noqa: E402


class TestUpstashRedisSharding(unittest.TestCase):
    def test_shard_routing_prefixes(self):
        self.assertEqual(CacheHelper._resolve_shard("content:topic:5"), "content")
        self.assertEqual(CacheHelper._resolve_shard("topics:chapter:2"), "topics")
        self.assertEqual(CacheHelper._resolve_shard("topic:9"), "topics")
        self.assertEqual(CacheHelper._resolve_shard("subjects:course:1"), "subjects")
        self.assertEqual(CacheHelper._resolve_shard("chapters:subject:4"), "subjects")
        self.assertEqual(CacheHelper._resolve_shard("courses:user:1"), "courses")
        self.assertEqual(CacheHelper._resolve_shard("course:1"), "courses")
        self.assertEqual(CacheHelper._resolve_shard("enrollments:user:1"), "default")
        self.assertEqual(CacheHelper._resolve_shard("admin:dashboard:stats"), "default")

    def test_multi_upstash_shards_and_exact_delete_fast_path(self):
        clients = {}

        def _fake_redis(url, token):
            c = MagicMock()
            c.url = url
            c.delete.return_value = 1
            c.get.return_value = '{"ok": true}'
            clients[url] = c
            return c

        upstash_mod = types.ModuleType("upstash_redis")
        upstash_mod.Redis = _fake_redis

        env = {
            "UPSTASH_REDIS_REST_URL": "https://default.upstash.io",
            "UPSTASH_REDIS_REST_TOKEN": "t0",
            "UPSTASH_REDIS_CONTENT_URL": "https://content.upstash.io",
            "UPSTASH_REDIS_CONTENT_TOKEN": "t1",
            "UPSTASH_REDIS_COURSES_URL": "https://courses.upstash.io",
            "UPSTASH_REDIS_COURSES_TOKEN": "t2",
        }

        with patch.dict(sys.modules, {"upstash_redis": upstash_mod}), patch.dict(os.environ, env, clear=False):
            ch = CacheHelper()
            self.assertEqual(ch.backend, "upstash")

            # Content goes to content shard
            self.assertEqual(ch.get("content:topic:10"), {"ok": True})
            clients["https://content.upstash.io"].get.assert_called_once_with("content:topic:10")

            # Unconfigured topics shard falls back to default shard
            self.assertEqual(ch.get("topics:chapter:3"), {"ok": True})
            clients["https://default.upstash.io"].get.assert_called_once_with("topics:chapter:3")

            # Exact-key invalidation skips KEYS scan
            deleted = ch.delete_pattern("courses:user:1")
            self.assertEqual(deleted, 1)
            clients["https://courses.upstash.io"].delete.assert_called_once_with("courses:user:1")
            clients["https://courses.upstash.io"].keys.assert_not_called()


if __name__ == "__main__":
    unittest.main()
