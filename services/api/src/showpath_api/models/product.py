import uuid

from sqlalchemy import Boolean, ForeignKey, Text
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from showpath_api.db.base import Base


class Product(Base):
    __tablename__ = "products"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    # Unique across all companies, because POST /meetings finds a product by slug alone.
    slug: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    # Website domains of the product, e.g. ["localhost:3000"]
    domains: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default="{}")
    # Customer links can only be made for live products (see routes/evals.py).
    is_live: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    logo_url: Mapped[str | None] = mapped_column(Text, nullable=True)
