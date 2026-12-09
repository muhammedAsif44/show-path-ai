"""Run with: uv run python -m showpath_agent"""

from showpath_agent.config import get_settings
from showpath_agent.hello import greeting


def main() -> None:
    settings = get_settings()
    print(greeting())
    print(f"environment: {settings.env}")


if __name__ == "__main__":
    main()
