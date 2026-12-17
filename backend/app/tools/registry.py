"""Tool registry. Agents can only call tools that are (a) built in here, (b) enabled for the workspace and
(c) explicitly assigned to the agent version. The LLM can never run code, shell, SQL or free network requests."""

import ast
import json
import math
import operator
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.core.config import get_settings
from app.tools.netguard import UrlNotAllowed, validate_url

MAX_TOOL_OUTPUT_CHARS = 4000


class ToolError(Exception):
    """Expected, user-presentable failure (returned to the model as an error result)."""


@dataclass
class ToolSpec:
    name: str
    display_name: str
    description: str
    args_model: type[BaseModel]
    handler: Callable[[Any, dict], Any]
    default_config: dict = field(default_factory=dict)
    risk: str = "low"  # shown in the UI


# ---- calculator ------------------------------------------------------------------------------

_BIN = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_FUNCS = {"sqrt": math.sqrt, "abs": abs, "round": round, "min": min, "max": max}


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ToolError("Exponent too large")
        return _BIN[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS and not node.keywords:
        return _FUNCS[node.func.id](*[_eval(a) for a in node.args])
    raise ToolError("Unsupported expression. Use numbers, + - * / // % **, parentheses, sqrt/abs/round/min/max")


class CalculatorArgs(BaseModel):
    expression: str = Field(max_length=200, description="Arithmetic expression, e.g. '(12.5 * 4) / 2'")


def _calculator(args: CalculatorArgs, config: dict) -> str:
    try:
        result = _eval(ast.parse(args.expression, mode="eval"))
    except (SyntaxError, ZeroDivisionError, OverflowError, ValueError, TypeError) as exc:
        raise ToolError(f"Cannot evaluate expression: {exc}") from exc
    return str(result)


# ---- current_time ----------------------------------------------------------------------------


class CurrentTimeArgs(BaseModel):
    timezone: str = Field(default="UTC", max_length=64, description="IANA timezone name, e.g. 'Asia/Karachi'")


def _current_time(args: CurrentTimeArgs, config: dict) -> str:
    try:
        tz = ZoneInfo(args.timezone)
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        raise ToolError(f"Unknown timezone '{args.timezone}'") from exc
    return datetime.now(UTC).astimezone(tz).isoformat()


# ---- json_extract ----------------------------------------------------------------------------


class JsonExtractArgs(BaseModel):
    json_text: str = Field(max_length=100_000, description="A JSON document as text")
    path: str = Field(max_length=200, description="Dotted path with optional [index], e.g. 'items[0].name'")


def _json_extract(args: JsonExtractArgs, config: dict) -> Any:
    try:
        node = json.loads(args.json_text)
    except json.JSONDecodeError as exc:
        raise ToolError(f"Invalid JSON: {exc.msg}") from exc
    for part in re.findall(r"[^.\[\]]+|\[\d+\]", args.path):
        try:
            node = node[int(part[1:-1])] if part.startswith("[") else node[part]
        except (KeyError, IndexError, TypeError):
            raise ToolError(f"Path '{args.path}' not found") from None
    return node


# ---- text_stats ------------------------------------------------------------------------------


class TextStatsArgs(BaseModel):
    text: str = Field(max_length=100_000)


def _text_stats(args: TextStatsArgs, config: dict) -> dict:
    t = args.text
    return {
        "characters": len(t),
        "words": len(t.split()),
        "lines": len(t.splitlines()) or (1 if t else 0),
        "sentences": len([s for s in re.split(r"[.!?]+", t) if s.strip()]),
    }


# ---- http_get (allowlisted, https only, SSRF-guarded) -----------------------------------------


class HttpGetArgs(BaseModel):
    url: str = Field(max_length=2000, description="https URL on the allowlisted domains")


def _http_get(args: HttpGetArgs, config: dict) -> str:
    settings = get_settings()
    try:
        validate_url(args.url, config.get("allowed_domains", []))
    except UrlNotAllowed as exc:
        raise ToolError(str(exc)) from exc
    try:
        with httpx.Client(timeout=settings.http_tool_timeout_seconds, follow_redirects=False) as client:
            with client.stream("GET", args.url, headers={"User-Agent": "CortexAgentHub/1.0"}) as resp:
                ctype = resp.headers.get("content-type", "")
                if not any(k in ctype for k in ("text/", "json", "xml")):
                    raise ToolError(f"Unsupported content type '{ctype}'")
                body = b""
                for chunk in resp.iter_bytes():
                    body += chunk
                    if len(body) > settings.http_tool_max_bytes:
                        body = body[: settings.http_tool_max_bytes]
                        break
                return f"HTTP {resp.status_code}\n" + body.decode(resp.encoding or "utf-8", errors="replace")
    except httpx.HTTPError as exc:
        raise ToolError(f"Request failed: {type(exc).__name__}") from exc


REGISTRY: dict[str, ToolSpec] = {
    s.name: s
    for s in [
        ToolSpec("calculator", "Calculator", "Safely evaluate an arithmetic expression.", CalculatorArgs, _calculator),
        ToolSpec("current_time", "Current time", "Get the current date and time in a timezone.",
                 CurrentTimeArgs, _current_time),
        ToolSpec("json_extract", "JSON extract", "Extract a value from JSON text using a dotted path.",
                 JsonExtractArgs, _json_extract),
        ToolSpec("text_stats", "Text statistics", "Count characters, words, lines and sentences in text.",
                 TextStatsArgs, _text_stats),
        ToolSpec("http_get", "HTTP GET (allowlisted)",
                 "Fetch a public https page from an allowlisted domain. Disabled for all domains until a "
                 "Designer adds allowed domains.",
                 HttpGetArgs, _http_get, default_config={"allowed_domains": []}, risk="network"),
    ]
}


# ---- execution -------------------------------------------------------------------------------


@dataclass
class ToolResult:
    ok: bool
    content: str
    duration_ms: int
    denied: bool = False


class ToolExecutor:
    """Executes tool calls for ONE agent run, restricted to the tools it was constructed with."""

    def __init__(self, allowed: dict[str, dict]):
        # allowed: tool name -> workspace-level config. Only names present in REGISTRY are kept.
        self._allowed = {n: cfg for n, cfg in allowed.items() if n in REGISTRY}

    def schemas(self) -> list[dict]:
        return [
            {
                "type": "function",
                "function": {
                    "name": n,
                    "description": REGISTRY[n].description,
                    "parameters": REGISTRY[n].args_model.model_json_schema(),
                },
            }
            for n in self._allowed
        ]

    def __bool__(self) -> bool:
        return bool(self._allowed)

    def call(self, name: str, raw_arguments: str) -> ToolResult:
        start = time.monotonic()

        def done(ok: bool, content: str, denied: bool = False) -> ToolResult:
            return ToolResult(ok, content[:MAX_TOOL_OUTPUT_CHARS], int((time.monotonic() - start) * 1000), denied)

        if name not in self._allowed:  # authorization gate: unassigned/unknown tools never run
            return done(False, f"Error: tool '{name}' is not available to this agent", denied=True)
        spec = REGISTRY[name]
        try:
            args = spec.args_model.model_validate_json(raw_arguments or "{}")
        except ValidationError as exc:
            return done(False, "Error: invalid arguments: " + "; ".join(e["msg"] for e in exc.errors()))
        try:
            result = spec.handler(args, self._allowed[name])
        except ToolError as exc:
            return done(False, f"Error: {exc}")
        except Exception as exc:  # a buggy tool must not crash the run
            return done(False, f"Error: tool failed ({type(exc).__name__})")
        return done(True, result if isinstance(result, str) else json.dumps(result, default=str))
