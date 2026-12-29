"""What only the public demo needs. All of it is off unless NYAYALENS_PUBLIC_DEMO is true."""

import hashlib
import ipaddress
import secrets
import threading
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

MAX_BODY_BYTES = 20_000  # A question has at most 1,000 characters, and a quote 5,000


class LimitReached(Exception):
    def __init__(self, everyone: bool, seconds: int) -> None:
        super().__init__("everyone" if everyone else "visitor")
        self.everyone = everyone
        self.seconds = seconds  # Until the next day starts


def _now() -> datetime:
    return datetime.now(UTC)


class DailyLimits:
    """Counts in memory only, so a restart of the server also starts the count again.

    Addresses are kept as a hash with a random secret of this run, and never logged.
    """

    def __init__(
        self, per_visitor: int, for_everyone: int, now: Callable[[], datetime] = _now
    ) -> None:
        self._per_visitor = per_visitor
        self._for_everyone = for_everyone
        self._now = now
        self._secret = secrets.token_bytes(16)
        self._lock = threading.Lock()
        self._day = now().date()
        self._used: Counter[str] = Counter()

    def _key(self, visitor: str) -> str:
        return hashlib.sha256(self._secret + visitor.encode()).hexdigest()

    def take(self, visitor: str) -> None:
        """Counts one use, or raises LimitReached without counting it."""
        with self._lock:
            now = self._now()
            if now.date() != self._day:
                self._day = now.date()
                self._used.clear()
            key = self._key(visitor)
            everyone = self._used.total() >= self._for_everyone
            if everyone or self._used[key] >= self._per_visitor:
                tomorrow = datetime(now.year, now.month, now.day, tzinfo=UTC) + timedelta(days=1)
                raise LimitReached(everyone, max(1, round((tomorrow - now).total_seconds())))
            self._used[key] += 1

    def give_back(self, visitor: str) -> None:
        """For a question that did not use the AI service."""
        with self._lock:
            key = self._key(visitor)
            if self._used[key] > 0:
                self._used[key] -= 1


def visitor_of(request: Request) -> str:
    """The visitor's address, as reported by the servers in front of us.

    A visitor may be able to fake it. The limit for everyone does not use it.
    """
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0]
    direct = request.client.host if request.client else ""
    for found in (request.headers.get("cf-connecting-ip", ""), forwarded, direct):
        try:
            address = ipaddress.ip_address(found.strip())
        except ValueError:
            continue
        if address.version == 6:  # One home has very many of these, but they share the first half
            return str(ipaddress.ip_network((address, 64), strict=False))
        return str(address)
    return "unknown"


def open_to_page(app: FastAPI, page_origin: str) -> None:
    """Browsers may read our replies only on this one page."""

    @app.middleware("http")
    async def small_requests_only(request: Request, call_next):
        if request.method == "POST":
            length = request.headers.get("content-length", "")
            if not length.isdigit() or int(length) > MAX_BODY_BYTES:
                return JSONResponse({"detail": "The request is too long."}, status_code=413)
        return await call_next(request)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[page_origin],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        expose_headers=["Retry-After"],
        max_age=7200,
    )


def use_one_model_thread() -> None:
    """The free server has 0.1 CPU. Several threads spend most of it on waiting for each other.

    Set here and not in the search code, which stays as it was evaluated. The vectors are the same.
    """
    import onnxruntime

    if getattr(onnxruntime.SessionOptions, "one_thread", False):
        return

    class OneThread(onnxruntime.SessionOptions):
        one_thread = True

        def __init__(self) -> None:
            super().__init__()
            self.intra_op_num_threads = 1

    onnxruntime.SessionOptions = OneThread
