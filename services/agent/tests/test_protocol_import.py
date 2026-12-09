from showpath_protocol import ChatMessage, parse_message


def test_agent_can_use_shared_protocol() -> None:
    message = parse_message(
        '{"v": 1, "id": "6f1c2b9e-3d4a-4b5c-8d6e-7f8091a2b3c4", "ts": 1765270000000,'
        ' "type": "chat", "text": "Hi"}'
    )
    assert isinstance(message, ChatMessage)
