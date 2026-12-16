"""Small types shared by several schemas."""

from typing import Annotated, Literal

from pydantic import StringConstraints

Language = Literal["en", "ml", "hi"]
MeetingStatus = Literal["created", "live", "ended"]
# A role key of the product (roles table), e.g. "accountant". "other" means "not sure".
Role = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[a-z][a-z0-9_]{1,30}$")
]
