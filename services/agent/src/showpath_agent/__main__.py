"""Start the agent worker.

uv run python -m showpath_agent dev      (development: reloads on code changes)
uv run python -m showpath_agent start    (production)
"""

from dotenv import load_dotenv

# The LiveKit and AI provider SDKs read their keys from environment variables, so load .env first.
load_dotenv()

from livekit.agents import cli  # noqa: E402

from showpath_agent.agent import server  # noqa: E402

if __name__ == "__main__":
    cli.run_app(server)
