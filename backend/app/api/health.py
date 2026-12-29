from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app import __version__

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str
    answers_ready: bool  # False while the models and judgments are still loading


@router.get("/health")
async def health(request: Request) -> HealthResponse:
    """Confirms that the API is running. Database and index checks come with those parts."""
    ready = request.app.state.answers.ready
    return HealthResponse(status="ok", version=__version__, answers_ready=ready)
