"""Gives every request a unique ID and writes one summary log line."""

import logging
import time
from collections.abc import Awaitable, Callable
from uuid import uuid4

from fastapi import Request, Response

from app.core.logging import request_id_var

logger = logging.getLogger(__name__)
CallNext = Callable[[Request], Awaitable[Response]]


async def request_id_middleware(request: Request, call_next: CallNext) -> Response:
    generated_uuid = uuid4().hex
    token = request_id_var.set(generated_uuid)
    request.state.request_id = generated_uuid
    start_time = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["X-Request-ID"] = generated_uuid
        return response

    except Exception:
        status = 500
        raise

    finally:
        duration_ms = (time.perf_counter() - start_time) * 1000

        logger.info(
            "request completed",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status": status,
                "duration_ms": round(duration_ms, 2),
            },
        )

        request_id_var.reset(token)
