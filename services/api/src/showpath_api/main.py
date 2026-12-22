"""FastAPI entry point. Run with: uv run uvicorn showpath_api.main:app --reload"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from showpath_api.config import get_settings
from showpath_api.logging import configure_logging, request_id_middleware
from showpath_api.routes import (
    auth,
    booking,
    documents,
    evals,
    handoffs,
    health,
    insights,
    internal,
    internal_handoff,
    invites,
    meetings,
    pages,
    plans,
    presenter,
    products,
    share,
    teach,
    team,
    workflows,
)


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(title="Showpath API", version="0.0.0")
    app.middleware("http")(request_id_middleware)
    # CORS: only the meet and admin addresses from .env may call the API from a browser.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_credentials=True,  # the admin panel sends its session cookie
        allow_headers=["Content-Type", "X-Request-ID", "X-Requested-With"],
        expose_headers=["X-Request-ID"],
    )
    app.include_router(health.router)
    app.include_router(invites.router)
    app.include_router(documents.router)
    app.include_router(internal.router)
    app.include_router(meetings.router)
    for module in (auth, team, products, pages, workflows, presenter, share, teach, evals):
        app.include_router(module.router)
    app.include_router(evals.worker)
    app.include_router(plans.router)
    app.include_router(plans.agent)
    app.include_router(booking.public)
    app.include_router(booking.admin)
    app.include_router(internal_handoff.router)
    app.include_router(handoffs.router)
    app.include_router(handoffs.company)
    app.include_router(insights.router)
    return app


app = create_app()
