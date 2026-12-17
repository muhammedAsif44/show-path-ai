"""Product knowledge: page cards, workflows (with steps), documents, and search chunks.

Every table has company_id + product_id and is protected by Row-Level Security (migration 0003):
the database itself hides rows of other companies.
"""

import uuid
from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column

from showpath_api.db.base import Base

# Size of one embedding (BAAI/bge-small-en-v1.5). A model with another size needs a migration.
EMBEDDING_DIM = 384


def _id() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _company() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), ForeignKey("companies.id"), nullable=False, index=True)


def _product() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), ForeignKey("products.id"), nullable=False, index=True)


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class PageCard(Base):
    """One page of the product, e.g. "Invoices list"."""

    __tablename__ = "page_cards"
    __table_args__ = (UniqueConstraint("product_id", "key", name="uq_page_cards_product_key"),)

    id: Mapped[uuid.UUID] = _id()
    company_id: Mapped[uuid.UUID] = _company()
    product_id: Mapped[uuid.UUID] = _product()
    key: Mapped[str] = mapped_column(Text, nullable=False)  # stable name, e.g. "invoices-list"
    url_pattern: Mapped[str] = mapped_column(Text, nullable=False)  # e.g. "/invoices"
    title: Mapped[str] = mapped_column(Text, nullable=False)
    headings: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default="{}")
    description: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    # Menu names to click to get here, e.g. ["Front desk", "New booking"].
    menu_path: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default="{}")
    elements: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, server_default="[]"
    )
    screenshot_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = _created()


class Workflow(Base):
    """A task, e.g. "Create invoice"."""

    __tablename__ = "workflows"
    __table_args__ = (UniqueConstraint("product_id", "key", name="uq_workflows_product_key"),)

    id: Mapped[uuid.UUID] = _id()
    company_id: Mapped[uuid.UUID] = _company()
    product_id: Mapped[uuid.UUID] = _product()
    key: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    example_questions: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    created_at: Mapped[datetime] = _created()


class WorkflowStep(Base):
    __tablename__ = "workflow_steps"
    __table_args__ = (
        UniqueConstraint("workflow_id", "step_order", name="uq_workflow_steps_order"),
    )

    id: Mapped[uuid.UUID] = _id()
    company_id: Mapped[uuid.UUID] = _company()
    product_id: Mapped[uuid.UUID] = _product()
    workflow_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workflows.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    step_order: Mapped[int] = mapped_column(Integer, nullable=False)  # 1, 2, 3 ...
    key: Mapped[str] = mapped_column(Text, nullable=False)
    page_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("page_cards.id", ondelete="SET NULL"), nullable=True
    )
    target: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)  # {text, role, ...}
    narration: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)  # {en, ml?, hi?}
    optional: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")


class Document(Base):
    """An uploaded file (help article, PDF, Word file, web page)."""

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "status IN ('uploaded', 'processing', 'ready', 'failed')", name="ck_documents_status"
        ),
    )

    id: Mapped[uuid.UUID] = _id()
    company_id: Mapped[uuid.UUID] = _company()
    product_id: Mapped[uuid.UUID] = _product()
    filename: Mapped[str] = mapped_column(Text, nullable=False)
    file_key: Mapped[str] = mapped_column(Text, nullable=False)  # where the file is in MinIO/S3
    content_type: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="uploaded")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)  # why it failed, in plain words
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Chunk(Base):
    """One searchable piece of knowledge: part of a document, or a page card, or a workflow."""

    __tablename__ = "chunks"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('document', 'page_card', 'workflow', 'answer')", name="ck_chunks_kind"
        ),
    )

    id: Mapped[uuid.UUID] = _id()
    company_id: Mapped[uuid.UUID] = _company()
    product_id: Mapped[uuid.UUID] = _product()
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    page_card_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("page_cards.id", ondelete="CASCADE"), nullable=True
    )
    workflow_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workflows.id", ondelete="CASCADE"), nullable=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    heading: Mapped[str | None] = mapped_column(Text, nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    # Keyword search column, filled in by Postgres itself from heading + text.
    text_search: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed("to_tsvector('english', coalesce(heading, '') || ' ' || text)", persisted=True),
    )
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM), nullable=False)
    model_id: Mapped[str] = mapped_column(Text, nullable=False)  # which embedding model made it
    created_at: Mapped[datetime] = _created()
