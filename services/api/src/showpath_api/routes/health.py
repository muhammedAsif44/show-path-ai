from fastapi import APIRouter
from pydantic import BaseModel

from showpath_api.config import get_settings

router = APIRouter(tags=["health"])


class Health(BaseModel):
    status: str
    service: str
    env: str


@router.get("/health")
def health() -> Health:
    """Tiny endpoint. Returns 200 when the service is alive."""
    return Health(status="ok", service="showpath-api", env=get_settings().env)
