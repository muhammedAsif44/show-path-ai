"""Importing all models here lets Alembic see every table."""

from showpath_api.models.booking import Availability, Booking, MeetingRecap
from showpath_api.models.company import Company
from showpath_api.models.evals import EvalQuestion, EvalRun
from showpath_api.models.guide import GuideEvent, StepAlert
from showpath_api.models.handoff import Handoff, KnowledgeSuggestion, TranscriptLine
from showpath_api.models.insights import InsightQuestion, InsightRun, QuestionGroup
from showpath_api.models.invite import Invite
from showpath_api.models.knowledge import Chunk, Document, PageCard, Workflow, WorkflowStep
from showpath_api.models.meeting import Meeting
from showpath_api.models.plans import Customer, CustomerProgress, Plan, PlanItem, Role
from showpath_api.models.presenter import PresenterSettings
from showpath_api.models.product import Product
from showpath_api.models.teach import Draft, TeachEvent
from showpath_api.models.user import Membership, TeamInvite, User, UserSession

__all__ = [
    "Availability",
    "Booking",
    "Chunk",
    "Company",
    "Customer",
    "CustomerProgress",
    "Document",
    "Draft",
    "EvalQuestion",
    "EvalRun",
    "GuideEvent",
    "InsightQuestion",
    "InsightRun",
    "QuestionGroup",
    "Handoff",
    "Invite",
    "KnowledgeSuggestion",
    "Meeting",
    "MeetingRecap",
    "Membership",
    "PageCard",
    "Plan",
    "PlanItem",
    "PresenterSettings",
    "Product",
    "Role",
    "StepAlert",
    "TeachEvent",
    "TeamInvite",
    "TranscriptLine",
    "User",
    "UserSession",
    "Workflow",
    "WorkflowStep",
]
