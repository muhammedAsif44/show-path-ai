"""FastAPI entry point. Run with: uv run uvicorn showpath_api.main:app --reload"""

from fastapi import FastAPI
from pydantic import BaseModel

from showpath_api.config import get_settings


class Health(BaseModel):
    status: str
    service: str
    env: str


app = FastAPI(title="Showpath API", version="0.0.0")


@app.get("/health")
def health() -> Health:
    """Tiny hello-world endpoint. Returns 200 when the service is alive."""
    return Health(status="ok", service="showpath-api", env=get_settings().env)
