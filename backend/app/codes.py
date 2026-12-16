"""Codes the API returns instead of text.

The backend never sends a sentence to the user, only a code such as
DEADLINE_PASSED. The front looks the code up in a message file
(backend/i18n/<lang>.yaml, served at GET /api/messages) and shows the text.
The agent and the evaluation compare codes, which is more reliable than text.
"""
import re
from enum import StrEnum
from pathlib import Path

import yaml

I18N_DIR = Path(__file__).resolve().parent.parent / "i18n"
CODE_FORMAT = re.compile(r"^[A-Z][A-Z0-9_]*$")


class Code(StrEnum):
    """Codes raised by the application itself. Process codes live in the process model."""

    NOT_AUTHENTICATED = "NOT_AUTHENTICATED"
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    COURSE_NOT_FOUND = "COURSE_NOT_FOUND"
    INVALID_ACTOR = "INVALID_ACTOR"
    UNKNOWN_FORM = "UNKNOWN_FORM"
    FORM_NOT_FOR_ROLE = "FORM_NOT_FOR_ROLE"
    MISSING_FIELD = "MISSING_FIELD"
    INVALID_FIELD_TYPE = "INVALID_FIELD_TYPE"
    UNKNOWN_ACTIVITY = "UNKNOWN_ACTIVITY"
    ACTIVITY_NOT_FOR_ROLE = "ACTIVITY_NOT_FOR_ROLE"
    LANGUAGE_NOT_SUPPORTED = "LANGUAGE_NOT_SUPPORTED"
    # agent and MCP
    AGENT_PROPOSAL = "AGENT_PROPOSAL"
    AGENT_NOT_CONFIGURED = "AGENT_NOT_CONFIGURED"
    AGENT_GAVE_UP = "AGENT_GAVE_UP"
    UNKNOWN_TOOL = "UNKNOWN_TOOL"
    PENDING_NOT_FOUND = "PENDING_NOT_FOUND"


def load_messages() -> dict[str, dict[str, str]]:
    """Language -> code -> message, one file per language."""
    out = {}
    for path in sorted(I18N_DIR.glob("*.yaml")):
        with open(path, encoding="utf-8") as f:
            out[path.stem] = yaml.safe_load(f)
    return out


MESSAGES = load_messages()


def model_codes(model: dict) -> set[str]:
    """Every code the process model can return."""
    codes = {c["error"] for c in model["conditions"].values()}
    codes |= {r["reason"] for r in model["recommendation"]}
    codes.add(model["idle_reason"])
    return codes


def check_messages(model: dict, messages: dict = MESSAGES) -> None:
    """Fail at startup if a code has no message in some language."""
    needed = model_codes(model) | {c.value for c in Code}
    errors = [f"{lang}: no message for {sorted(needed - set(msgs))}"
              for lang, msgs in messages.items() if needed - set(msgs)]
    if not messages:
        errors.append(f"no message files in {I18N_DIR}")
    if errors:
        raise ValueError("Missing messages:\n  " + "\n  ".join(errors))
