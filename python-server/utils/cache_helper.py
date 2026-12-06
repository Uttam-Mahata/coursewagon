# utils/cache_helper.py
"""
Redis-based caching utility with sharded Upstash Redis (REST) as primary,
falling back to standard Redis, then in-memory cache.
"""
import os
import json
import logging
import functools
import fnmatch
import time
from typing import Optional, Callable, Any
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

# In-memory cache as final fallback
_memory_cache: dict = {}
_memory_cache_timestamps: dict = {}

SHARD_ENV_MAP = {
    "default": ("UPSTASH_REDIS_REST_URL", "UPSTASH_REDIS_REST_TOKEN"),
    "content": ("UPSTASH_REDIS_CONTENT_URL", "UPSTASH_REDIS_CONTENT_TOKEN"),
    "topics": ("UPSTASH_REDIS_TOPICS_URL", "UPSTASH_REDIS_TOPICS_TOKEN"),
    "subjects": ("UPSTASH_REDIS_SUBJECTS_URL", "UPSTASH_REDIS_SUBJECTS_TOKEN"),
    "courses": ("UPSTASH_REDIS_COURSES_URL", "UPSTASH_REDIS_COURSES_TOKEN"),
}

PREFIX_TO_SHARD = {
    "content": "content",
    "topics": "topics",
    "topic": "topics",
    "subjects": "subjects",
    "subject": "subjects",
    "chapters": "subjects",
    "chapter": "subjects",
    "courses": "courses",
    "course": "courses",
    "published_courses": "courses",
    "popular_courses": "courses",
    "course_preview": "courses",
    "course_structure": "courses",
    "reviews": "courses",
}


class CacheHelper:
    """
    Cache helper — supports multiple sharded Upstash Redis (REST) instances
    (content, topics, subjects, courses, default), falling back to standard
    Redis, then in-memory cache.
    """

    def __init__(self):
        self.redis_client = None
        self.shard_clients: dict[str, Any] = {}
        self.use_redis = False
        self._is_upstash = False
        self._try_upstash() or self._try_standard_redis()
        if not self.use_redis:
            logger.info("Using in-memory cache (not persistent)")

    # ------------------------------------------------------------------
    # Connection & sharding helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _resolve_shard(key: str) -> str:
        """Map a cache key or prefix to its configured shard name."""
        head = key.split(":", 1)[0]
        return PREFIX_TO_SHARD.get(head, "default")

    def _get_client_for_key(self, key: str) -> Any:
        shard = self._resolve_shard(key)
        return self.shard_clients.get(shard) or self.shard_clients.get("default") or self.redis_client

    def _unique_clients(self) -> list[Any]:
        seen: set[int] = set()
        clients = []
        for client in [*self.shard_clients.values(), self.redis_client]:
            if client is not None and id(client) not in seen:
                seen.add(id(client))
                clients.append(client)
        return clients

    def _try_upstash(self) -> bool:
        try:
            from upstash_redis import Redis
        except ImportError:
            return False

        pool_by_creds: dict[tuple[str, str], Any] = {}
        connected_shards: dict[str, Any] = {}

        for shard_name, (url_env, token_env) in SHARD_ENV_MAP.items():
            url = os.environ.get(url_env)
            token = os.environ.get(token_env)
            if not url or not token:
                continue

            creds = (url, token)
            if creds in pool_by_creds:
                connected_shards[shard_name] = pool_by_creds[creds]
                continue

            try:
                client = Redis(url=url, token=token)
                client.ping()
                pool_by_creds[creds] = client
                connected_shards[shard_name] = client
                logger.info(f"Upstash Redis [{shard_name}] connected: {url}")
            except Exception as e:
                logger.warning(f"Upstash Redis [{shard_name}] connection failed: {e}")

        if not connected_shards:
            return False

        self.shard_clients = connected_shards
        self.redis_client = connected_shards.get("default") or next(iter(connected_shards.values()))
        self.use_redis = True
        self._is_upstash = True
        return True

    def _try_standard_redis(self) -> bool:
        try:
            import redis
            client = redis.Redis(
                host=os.environ.get("REDIS_HOST", "localhost"),
                port=int(os.environ.get("REDIS_PORT", "6379")),
                db=int(os.environ.get("REDIS_DB", "0")),
                password=os.environ.get("REDIS_PASSWORD") or None,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
            )
            client.ping()
            self.redis_client = client
            self.shard_clients = {"default": client}
            self.use_redis = True
            self._is_upstash = False
            logger.info(f"Redis connected: {os.environ.get('REDIS_HOST', 'localhost')}")
            return True
        except Exception as e:
            logger.warning(f"Standard Redis connection failed: {e}")
            return False

    # ------------------------------------------------------------------
    # Serialization
    # ------------------------------------------------------------------

    def _serialize(self, value: Any) -> Optional[str]:
        try:
            return json.dumps(value, default=str)
        except Exception as e:
            logger.error(f"Serialization error: {e}")
            return None

    def _deserialize(self, value: str) -> Any:
        try:
            return json.loads(value)
        except Exception as e:
            logger.error(f"Deserialization error: {e}")
            return None

    # ------------------------------------------------------------------
    # Core cache operations
    # ------------------------------------------------------------------

    def get(self, key: str) -> Optional[Any]:
        try:
            client = self._get_client_for_key(key) if self.use_redis else None
            if client is not None:
                value = client.get(key)
                if value is not None:
                    return self._deserialize(value)
            else:
                if key in _memory_cache:
                    expiry = _memory_cache_timestamps.get(key, 0)
                    if expiry == 0 or time.time() < expiry:
                        return _memory_cache[key]
                    _memory_cache.pop(key, None)
                    _memory_cache_timestamps.pop(key, None)
        except Exception as e:
            logger.error(f"Cache get error [{key}]: {e}")
        return None

    def set(self, key: str, value: Any, ttl: int = 300) -> bool:
        try:
            client = self._get_client_for_key(key) if self.use_redis else None
            if client is not None:
                serialized = self._serialize(value)
                if serialized is None:
                    return False
                client.set(key, serialized, ex=ttl)
                return True
            else:
                _memory_cache[key] = value
                _memory_cache_timestamps[key] = time.time() + ttl
                return True
        except Exception as e:
            logger.error(f"Cache set error [{key}]: {e}")
        return False

    def delete(self, key: str) -> bool:
        try:
            client = self._get_client_for_key(key) if self.use_redis else None
            if client is not None:
                client.delete(key)
            else:
                _memory_cache.pop(key, None)
                _memory_cache_timestamps.pop(key, None)
            return True
        except Exception as e:
            logger.error(f"Cache delete error [{key}]: {e}")
        return False

    def delete_pattern(self, pattern: str) -> int:
        """Delete all keys matching a glob pattern (e.g. 'courses:*')."""
        count = 0
        try:
            if self.use_redis:
                has_glob = any(ch in pattern for ch in ("*", "?", "["))
                if not has_glob:
                    client = self._get_client_for_key(pattern)
                    if client is not None:
                        return int(client.delete(pattern) or 0)
                    return 0

                # Extract literal prefix before first glob character to target a single shard if possible
                prefix = pattern.split("*", 1)[0].split("?", 1)[0].split("[", 1)[0].rstrip(":")
                if prefix:
                    targets = [self._get_client_for_key(prefix)]
                else:
                    targets = self._unique_clients()

                for client in targets:
                    if client is None:
                        continue
                    keys = client.keys(pattern)
                    if keys:
                        count += int(client.delete(*keys) or 0)
            else:
                to_delete = [k for k in _memory_cache if fnmatch.fnmatch(k, pattern)]
                for k in to_delete:
                    _memory_cache.pop(k, None)
                    _memory_cache_timestamps.pop(k, None)
                count = len(to_delete)
        except Exception as e:
            logger.error(f"Cache delete_pattern error [{pattern}]: {e}")
        return count

    def clear_all(self) -> bool:
        try:
            if self.use_redis:
                for client in self._unique_clients():
                    client.flushdb()
            else:
                _memory_cache.clear()
                _memory_cache_timestamps.clear()
            return True
        except Exception as e:
            logger.error(f"Cache clear_all error: {e}")
            return False

    @property
    def backend(self) -> str:
        if not self.use_redis:
            return "memory"
        return "upstash" if getattr(self, "_is_upstash", False) else "redis"


# Global singleton
cache_helper = CacheHelper()


def cached(ttl: int = 300, key_prefix: str = ""):
    """
    Decorator to cache function results.

    Usage:
        @cached(ttl=600, key_prefix="course")
        def get_course(course_id):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            prefix = key_prefix or func.__name__
            parts = [prefix] + [str(a) for a in args]
            parts += [f"{k}:{v}" for k, v in sorted(kwargs.items())]
            cache_key = ":".join(parts)

            cached_value = cache_helper.get(cache_key)
            if cached_value is not None:
                logger.debug(f"Cache hit [{cache_key}]")
                return cached_value

            logger.debug(f"Cache miss [{cache_key}]")
            result = func(*args, **kwargs)
            if result is not None:
                cache_helper.set(cache_key, result, ttl)
            return result
        return wrapper
    return decorator


def invalidate_cache(pattern: str) -> int:
    """Invalidate cache entries matching a glob pattern."""
    count = cache_helper.delete_pattern(pattern)
    logger.info(f"Invalidated {count} cache entries matching: {pattern}")
    return count
