"""Small types shared by several schemas."""

from typing import Literal

Language = Literal["en", "ml", "hi"]
MeetingStatus = Literal["created", "live", "ended"]
# Roles are a fixed list for now. A per-company roles table comes with learning plans (Phase 6).
Role = Literal["accountant", "sales", "admin", "other"]
