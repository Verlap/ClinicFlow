"""Per-client request limits, a stopgap while the public API has no authentication.

Counters live in this process's memory: they reset when the service restarts or sleeps and are
not shared between instances. That is enough for the demo (one process) and needs no Redis.
"""

import math
import time
from collections import OrderedDict, deque
from collections.abc import Callable
from ipaddress import IPv6Address, ip_address

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from app.shared.presentation.errors import error_response

WINDOW_SECONDS = 60.0
MAX_TRACKED_CLIENTS = 10_000
RATE_LIMITED_MESSAGE = "Demasiadas peticiones. Espera un momento e inténtalo de nuevo."
UNKNOWN_CLIENT = "unknown"

_READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class SlidingWindowLimiter:
    """Allows ``limit`` hits per key in any 60-second span. Rejected hits do not count.

    Memory is bounded: past ``max_keys`` the key that has gone longest without an accepted hit
    is forgotten.
    """

    def __init__(
        self,
        limit: int,
        *,
        max_keys: int = MAX_TRACKED_CLIENTS,
        timer: Callable[[], float] = time.monotonic,
    ) -> None:
        self._limit = limit
        self._max_keys = max_keys
        self._timer = timer
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()

    def hit(self, key: str) -> float | None:
        """Record a hit. Return ``None`` if allowed, or the seconds until the next free one."""
        now = self._timer()
        hits = self._hits.setdefault(key, deque())
        while hits and now - hits[0] >= WINDOW_SECONDS:
            hits.popleft()
        if len(hits) >= self._limit:
            return WINDOW_SECONDS - (now - hits[0])
        hits.append(now)
        self._hits.move_to_end(key)
        if len(self._hits) > self._max_keys:
            self._hits.popitem(last=False)
        return None


def client_key(scope: Scope, ip_header: str | None) -> str:
    """Identify the client by IP; an IPv6 client by its /64, which one user fully controls.

    ``ip_header`` is the header where a trusted proxy puts the real IP. Without a proxy it must
    be ``None``: anyone could send it.
    """
    client = scope.get("client")
    raw = str(client[0]) if client else UNKNOWN_CLIENT
    if ip_header is not None:
        raw = Headers(scope=scope).get(ip_header, raw).strip()
    try:
        address = ip_address(raw)
    except ValueError:
        return UNKNOWN_CLIENT
    if isinstance(address, IPv6Address):
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        return f"{IPv6Address(int(address) >> 64 << 64)}/64"
    return str(address)


class RateLimitMiddleware:
    """Answers ``429 rate_limited`` past the limit. Reads and writes count separately.

    A limit of 0 turns that limit off.
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        reads_per_minute: int,
        writes_per_minute: int,
        client_ip_header: str | None = None,
        timer: Callable[[], float] = time.monotonic,
    ) -> None:
        self._app = app
        self._client_ip_header = client_ip_header
        self._reads = _limiter(reads_per_minute, timer)
        self._writes = _limiter(writes_per_minute, timer)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            limiter = self._reads if scope["method"] in _READ_METHODS else self._writes
            retry_after = (
                None if limiter is None else limiter.hit(client_key(scope, self._client_ip_header))
            )
            if retry_after is not None:
                response = error_response(
                    429,
                    "rate_limited",
                    RATE_LIMITED_MESSAGE,
                    headers={"Retry-After": str(max(1, math.ceil(retry_after)))},
                )
                await response(scope, receive, send)
                return
        await self._app(scope, receive, send)


def _limiter(limit: int, timer: Callable[[], float]) -> SlidingWindowLimiter | None:
    return SlidingWindowLimiter(limit, timer=timer) if limit > 0 else None
