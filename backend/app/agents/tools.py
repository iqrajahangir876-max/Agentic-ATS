"""Tool registry: agents call tools by name. Each tool has a description and a JSON input schema.

Calls go through ToolRegistry.call which enforces the per-tool retry cap and
returns timing so the runner can write a trace step.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class Tool:
    name: str
    description: str
    input_schema: dict
    fn: Callable[..., Any]
    model_id: Callable[[], str] | str | None = None

    def model(self) -> str | None:
        return self.model_id() if callable(self.model_id) else self.model_id


@dataclass
class ToolResult:
    output: Any
    latency_ms: float
    attempts: int
    model_id: str | None
    tokens: int = 0
    cost_usd: float = 0.0
    extra: dict = field(default_factory=dict)


class ToolError(Exception):
    pass


class ToolRegistry:
    def __init__(self, max_retries: int = 2):
        self.tools: dict[str, Tool] = {}
        self.max_retries = max_retries

    def register(self, tool: Tool) -> None:
        self.tools[tool.name] = tool

    def describe(self) -> list[dict]:
        return [{"name": t.name, "description": t.description, "input_schema": t.input_schema,
                 "model_id": t.model()} for t in self.tools.values()]

    def _validate(self, tool: Tool, kwargs: dict) -> None:
        req = tool.input_schema.get("required", [])
        missing = [r for r in req if r not in kwargs]
        if missing:
            raise ToolError(f"{tool.name}: missing required inputs {missing}")

    def call(self, name: str, **kwargs) -> ToolResult:
        if name not in self.tools:
            raise ToolError(f"Unknown tool {name}")
        tool = self.tools[name]
        self._validate(tool, kwargs)
        last: Exception | None = None
        for attempt in range(1, self.max_retries + 2):
            t = time.perf_counter()
            try:
                out = tool.fn(**kwargs)
                ms = (time.perf_counter() - t) * 1000
                tokens = cost = 0
                model = tool.model()
                if isinstance(out, dict) and "_meta" in out:
                    meta = out.pop("_meta")
                    tokens, cost = meta.get("tokens", 0), meta.get("cost_usd", 0.0)
                    model = meta.get("model_id", model)
                return ToolResult(out, ms, attempt, model, tokens, cost)
            except Exception as exc:  # retry
                last = exc
                time.sleep(0.2 * attempt)
        raise ToolError(f"{name} failed after {self.max_retries + 1} attempts: {last}")
