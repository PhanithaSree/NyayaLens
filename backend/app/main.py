from fastapi import FastAPI

from app import __version__
from app.api import answers, health
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.public_demo import open_to_page, use_one_model_thread
from app.core.request_id import request_id_middleware


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    service = answers.AnswerService(settings)
    app = FastAPI(
        title="NyayaLens API",
        version=__version__,
        lifespan=service.lifespan,
        docs_url="/docs" if settings.api_docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.api_docs_enabled else None,
    )
    if settings.public_demo and settings.page_origin:
        use_one_model_thread()
        open_to_page(app, settings.page_origin)
    app.middleware("http")(request_id_middleware)
    register_error_handlers(app)
    app.state.answers = service
    app.include_router(health.router, prefix="/api")
    app.include_router(answers.router, prefix="/api")
    return app


app = create_app()
