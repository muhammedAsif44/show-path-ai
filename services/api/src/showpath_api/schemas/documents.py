import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class DocumentOut(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    filename: str
    status: Literal["uploaded", "processing", "ready", "failed"]
    error: str | None
    size_bytes: int
    chunks: int
    created_at: datetime
    updated_at: datetime
