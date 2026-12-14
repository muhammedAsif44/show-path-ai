"""Tests must not depend on your real services/agent/.env (keys, chosen providers, models)."""

import os
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)  # Settings reads ".env" from the current folder: none here
    for name in list(os.environ):
        if name.startswith("SHOWPATH_AGENT_") or name in {
            "GROQ_API_KEY",
            "GEMINI_API_KEY",
            "ELEVEN_API_KEY",
        }:
            monkeypatch.delenv(name, raising=False)
