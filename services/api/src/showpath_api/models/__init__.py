"""Importing all models here lets Alembic see every table."""

from showpath_api.models.company import Company
from showpath_api.models.guide import GuideEvent, StepAlert
from showpath_api.models.invite import Invite
from showpath_api.models.knowledge import Chunk, Document, PageCard, Workflow, WorkflowStep
from showpath_api.models.meeting import Meeting
from showpath_api.models.product import Product

__all__ = [
    "Chunk",
    "Company",
    "Document",
    "GuideEvent",
    "Invite",
    "Meeting",
    "PageCard",
    "Product",
    "StepAlert",
    "Workflow",
    "WorkflowStep",
]
