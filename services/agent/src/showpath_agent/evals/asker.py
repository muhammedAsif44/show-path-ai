"""Asks Maya's brain a question the way the meeting does, with no voice and no meeting.

LlmAsker uses the real prompt, the real tools and the real knowledge library. Tests use a fake
Asker. The record it returns (final text + every tool call with its result) is what scorers read.
"""

import json
from dataclasses import dataclass, field
from typing import Any, Protocol

from livekit.agents import llm

from showpath_agent.evals.scorers import ToolCall

MAX_ROUNDS = 4  # the brain may call tools a few times before it answers


@dataclass
class Answer:
    text: str
    calls: list[ToolCall] = field(default_factory=list)

    @property
    def evidence(self) -> str:
        """Everything her tools returned: the only facts she is allowed to use."""
        return "\n".join(c.result for c in self.calls) or "(no tool results)"


class Asker(Protocol):
    async def ask(self, question: str) -> Answer: ...


class LlmAsker:
    def __init__(self, brain: llm.LLM[Any], tools: list[Any], instructions: str) -> None:
        self._brain = brain
        self._tools = {tool.info.name: tool for tool in tools}
        self._tool_list = tools
        self._instructions = instructions

    async def ask(self, question: str) -> Answer:
        ctx = llm.ChatContext()
        ctx.add_message(role="system", content=self._instructions)
        ctx.add_message(role="user", content=question)
        calls: list[ToolCall] = []
        text = ""
        for _ in range(MAX_ROUNDS):
            text, requested = "", []
            async with self._brain.chat(chat_ctx=ctx, tools=self._tool_list) as stream:
                async for chunk in stream:
                    if chunk.delta is None:
                        continue
                    if chunk.delta.content:
                        text += chunk.delta.content
                    requested.extend(chunk.delta.tool_calls or [])
            if not requested:
                break
            for call in requested:
                result = await self._run(call)
                calls.append(ToolCall(call.name, call.arguments or "{}", result))
                ctx.insert(
                    llm.FunctionCall(call_id=call.call_id, name=call.name, arguments=call.arguments)
                )
                ctx.insert(
                    llm.FunctionCallOutput(
                        call_id=call.call_id, name=call.name, output=result, is_error=False
                    )
                )
        return Answer(text=text.strip(), calls=calls)

    async def _run(self, call: Any) -> str:
        tool = self._tools.get(call.name)
        if tool is None:
            return f"No tool named {call.name}."
        try:
            return str(await tool(**json.loads(call.arguments or "{}")))
        except Exception as error:  # a broken tool must not stop the exam
            return f"The tool failed: {type(error).__name__}"
