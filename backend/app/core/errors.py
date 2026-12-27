"""Turns unexpected errors into a safe response that includes the request ID."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    # This runs outside the request-ID middleware, so read the ID from request.state.
    request_id = getattr(request.state, "request_id", None)
    logger.error("unexpected error", exc_info=exc, extra={"request_id": request_id})
    return JSONResponse(
        status_code=500,
        content={"detail": "Something went wrong.", "request_id": request_id},
        headers={"X-Request-ID": request_id} if request_id else None,
    )


async def handle_invalid_request(request: Request, exc: Exception) -> JSONResponse:
    # The standard answer repeats the input, which can hold a private question
    fields = {str(error["loc"][-1]) for error in getattr(exc, "errors", list)()}
    return JSONResponse(
        status_code=422,
        content={
            "detail": f"The request is not valid. Please check: {', '.join(sorted(fields))}.",
            "request_id": getattr(request.state, "request_id", None),
        },
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, handle_invalid_request)
    app.add_exception_handler(Exception, handle_unexpected_error)
