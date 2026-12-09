from showpath_agent.hello import greeting


def test_greeting_default() -> None:
    assert greeting() == "Hello, world! Showpath agent is alive."


def test_greeting_with_name() -> None:
    assert "Asif" in greeting("Asif")
