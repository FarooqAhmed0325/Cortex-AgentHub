"""Safe `{{variable}}` substitution. No expression evaluation, so templates cannot execute code."""

import json
import re
from typing import Any

_VAR = re.compile(r"\{\{\s*([A-Za-z0-9_.]+)\s*\}\}")


def _as_text(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value, default=str)


def render(template: str, state: dict[str, Any]) -> str:
    def repl(m: re.Match) -> str:
        path = m.group(1)
        if path == "last_output":
            return _as_text(state.get("final", ""))
        if path == "feedback":
            return _as_text(state.get("feedback", ""))
        if path.startswith("input."):
            return _as_text(state.get("input", {}).get(path[6:], ""))
        if path.startswith("steps.") and path.endswith(".output"):
            return _as_text(state.get("outputs", {}).get(path[6:-7], ""))
        return ""

    return _VAR.sub(repl, template or "")
