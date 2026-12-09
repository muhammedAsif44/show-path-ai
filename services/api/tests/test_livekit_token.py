"""Decode a real token (signed with a fake test secret) and check what it allows."""

import datetime

import jwt
import pytest
from pydantic import SecretStr

from showpath_api.config import Settings
from showpath_api.livekit import LiveKitError, RealLiveKitGateway

SECRET = "test-secret-that-is-long-enough-for-hs256-signing"


def make_gateway(key: str = "test-key", secret: str = SECRET) -> RealLiveKitGateway:
    settings = Settings(
        livekit_url="wss://test.livekit.example",
        livekit_api_key=SecretStr(key),
        livekit_api_secret=SecretStr(secret),
        livekit_token_ttl_minutes=60,
    )
    return RealLiveKitGateway(settings)


def decode(token: str) -> dict[str, object]:
    return jwt.decode(token, SECRET, algorithms=["HS256"], options={"verify_aud": False})


def test_token_allows_only_one_room_and_the_right_sources() -> None:
    token = make_gateway().create_join_token(
        identity="customer-1", name="Ravi", room_name="meeting-abc"
    )
    claims = decode(token)
    video = claims["video"]
    assert isinstance(video, dict)
    assert video["roomJoin"] is True
    assert video["room"] == "meeting-abc"
    assert video["canPublish"] is True
    assert video["canPublishData"] is True
    assert set(video["canPublishSources"]) == {
        "camera",
        "microphone",
        "screen_share",
        "screen_share_audio",
    }
    # Must NOT grant admin powers
    assert not video.get("roomAdmin")
    assert not video.get("roomCreate")
    assert claims["sub"] == "customer-1"
    assert claims["name"] == "Ravi"
    assert claims["iss"] == "test-key"


def test_token_lasts_about_one_hour() -> None:
    token = make_gateway().create_join_token(identity="c", name="n", room_name="r")
    claims = decode(token)
    lifetime = datetime.timedelta(seconds=int(claims["exp"]) - int(claims["nbf"]))  # type: ignore[call-overload]
    assert datetime.timedelta(minutes=59) <= lifetime <= datetime.timedelta(minutes=61)


def test_token_never_contains_the_secret() -> None:
    token = make_gateway().create_join_token(identity="c", name="n", room_name="r")
    assert SECRET not in token
    assert SECRET not in str(decode(token))


def test_missing_keys_raise_a_clear_error() -> None:
    gateway = make_gateway(key="", secret="")
    with pytest.raises(LiveKitError):
        gateway.create_join_token(identity="c", name="n", room_name="r")
