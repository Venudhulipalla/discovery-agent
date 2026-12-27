"""Two ways to drive the same agent.

ClaudeBrain asks Claude what to do next. ReplayBrain plays back saved decisions,
so anyone can watch the agent work without an API key. Both go through the same
tools and the same gate.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_MODEL = "claude-sonnet-5-6"


@dataclass
class Call:
    id: str
    name: str
    input: dict


@dataclass
class Reply:
    content: list      # sent back to the model unchanged on the next turn
    calls: list[Call]


class ClaudeBrain:
    def __init__(self, system: str, tools: list[dict], model: str | None = None, client=None):
        if client is None:
            import anthropic  # only needed for live runs

            client = anthropic.Anthropic()
        self.client, self.system, self.tools = client, system, tools
        self.model = model or os.environ.get("DISCOVERY_MODEL", DEFAULT_MODEL)

    def reply(self, messages: list[dict]) -> Reply:
        response = self.client.messages.create(
            model=self.model,
            max_tokens=8000,
            system=self.system,
            tools=self.tools,
            messages=messages,
        )
        calls = [Call(b.id, b.name, dict(b.input)) for b in response.content if b.type == "tool_use"]
        return Reply(response.content, calls)


class ReplayBrain:
    """Plays saved turns. Each turn is a list of {"tool": ..., "input": {...}}."""

    def __init__(self, path: Path):
        self.turns = json.loads(path.read_text(encoding="utf-8"))["turns"]
        self.at = 0

    def reply(self, messages: list[dict]) -> Reply:
        if self.at >= len(self.turns):
            return Reply([], [])
        turn = self.turns[self.at]
        self.at += 1
        calls = [Call(f"replay-{self.at}-{n}", c["tool"], c.get("input", {})) for n, c in enumerate(turn)]
        content = [{"type": "tool_use", "id": c.id, "name": c.name, "input": c.input} for c in calls]
        return Reply(content, calls)
