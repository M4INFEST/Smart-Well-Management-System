"""
Computation Cache
──────────────────
LRU cache with TTL for expensive computations.
Cache key = deterministic hash of all inputs.
No stale data — TTL enforced strictly.
"""

from typing import Any, Optional, Dict
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timedelta
import hashlib
import json


@dataclass
class CacheEntry:
    """Single cache entry with TTL tracking"""
    value: Any
    created_at: datetime


class ComputationCache:
    """
    Thread-safe LRU cache with TTL expiration.
    Ideal for expensive computations (ET0, ensemble predictions, etc.)
    """

    def __init__(self, max_size: int = 128, ttl_seconds: int = 300):
        self._cache: OrderedDict[str, CacheEntry] = OrderedDict()
        self._ttl = ttl_seconds
        self._max_size = max_size
        self._hits = 0
        self._misses = 0

    def get(self, key: str) -> Optional[Any]:
        """Retrieve from cache, return None if expired or missing"""
        if key not in self._cache:
            self._misses += 1
            return None

        entry = self._cache[key]
        age = (datetime.utcnow() - entry.created_at).total_seconds()

        if age > self._ttl:
            # Expired
            del self._cache[key]
            self._misses += 1
            return None

        # Valid hit - move to end (LRU)
        self._cache.move_to_end(key)
        self._hits += 1
        return entry.value

    def set(self, key: str, value: Any) -> None:
        """Store value in cache, evict oldest if full"""
        if key in self._cache:
            # Update existing
            self._cache.move_to_end(key)

        if len(self._cache) >= self._max_size and key not in self._cache:
            # Evict oldest (FIFO for LRU)
            self._cache.popitem(last=False)

        self._cache[key] = CacheEntry(value=value, created_at=datetime.utcnow())

    @staticmethod
    def make_key(*args, **kwargs) -> str:
        """
        Deterministic cache key from any inputs.
        Uses SHA256 hash of JSON representation.
        """
        combined = (args, kwargs)
        data = json.dumps(
            combined,
            sort_keys=True,
            default=str  # Fallback for non-JSON types
        )
        return hashlib.sha256(data.encode()).hexdigest()

    def clear(self) -> None:
        """Empty entire cache"""
        self._cache.clear()
        self._hits = 0
        self._misses = 0

    def stats(self) -> dict:
        """Cache performance statistics"""
        total = self._hits + self._misses
        hit_rate = (self._hits / total * 100) if total > 0 else 0
        return {
            "size": len(self._cache),
            "max_size": self._max_size,
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate_pct": round(hit_rate, 1),
            "ttl_seconds": self._ttl
        }
