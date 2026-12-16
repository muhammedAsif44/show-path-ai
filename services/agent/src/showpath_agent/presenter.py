"""The company's presenter settings for one meeting. If they cannot be read, use the defaults."""

from dataclasses import dataclass, fields
from typing import Any


@dataclass(frozen=True)
class Presenter:
    name: str = "Maya"
    voice: str = ""  # "" = the voice from SHOWPATH_AGENT settings
    greeting: str = ""
    tone: str = "friendly"
    arrow_color: str = ""  # "" = coral
    avatar: str = "none"  # none | simli | anam
    avatar_id: str = ""

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> "Presenter":
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in names and isinstance(v, str)})


DEFAULT_GREETING = (
    "Greet the customer by name in one short, warm sentence and ask what they "
    "would like to learn first."
)


def greeting_instructions(presenter: Presenter) -> str:
    if not presenter.greeting:
        return DEFAULT_GREETING
    return (
        "Greet the customer by name. Use this greeting from the company, changing only what "
        f"is needed to sound natural: {presenter.greeting}"
    )
