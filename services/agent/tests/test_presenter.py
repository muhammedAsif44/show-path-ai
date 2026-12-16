from showpath_agent.meeting_state import MeetingState
from showpath_agent.messaging import strip_markdown
from showpath_agent.presenter import DEFAULT_GREETING, Presenter, greeting_instructions
from showpath_agent.prompts import build_instructions


def test_settings_from_the_api_ignore_unknown_fields() -> None:
    data = {"name": "Asha", "tone": "formal", "languages": ["en"], "arrow_color": "#112233"}
    presenter = Presenter.from_api(data)
    assert (presenter.name, presenter.tone, presenter.arrow_color) == ("Asha", "formal", "#112233")


def test_name_tone_and_greeting_reach_the_prompt() -> None:
    state = MeetingState.__new__(MeetingState)
    state.customer_name, state.role = "Ravi", "sales"
    text = build_instructions(state, "Orvyn PMS", Presenter(name="Asha", tone="formal"))
    assert "You are Asha" in text and "formal" in text and "{" not in text.split("\n")[0]
    assert greeting_instructions(Presenter()) == DEFAULT_GREETING
    assert "Namaste" in greeting_instructions(Presenter(greeting="Namaste!"))


def test_invisible_junk_is_removed_but_malayalam_joiners_stay() -> None:
    assert strip_markdown("Let’s ​​​ go") == "Let’s  go"
    assert "‍" in strip_markdown("അവന്‍")
