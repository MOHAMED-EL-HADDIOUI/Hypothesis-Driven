"""Prompt/version registry: SQL-v1, EXTRACTION-v1, SUMMARY-v1, CODE-v1, JUDGE-v1.

Versions are frozen strings rendered into run manifests, event logs, and
result records. A run fails on unknown skill. Prompts are NEVER tuned on
pilot outputs (changing them requires a new version + re-freeze).
"""

from __future__ import annotations

import hashlib
import string
from dataclasses import dataclass, field
from typing import Any

PROMPT_VERSIONS = {
    "sql": "SQL-v1",
    "extraction": "EXTRACTION-v1",
    "summarization": "SUMMARY-v1",
    "code": "CODE-v1",
    "judge": "JUDGE-v1",
}

_TEMPLATES = {
    "sql": (
        "[{v}] Answer with SQL only. Table info: {table}. Question: {question} "
        "Return rows as JSON list."
    ),
    "extraction": (
        "[{v}] Extract the requested fields from the document below. "
        "Return strict JSON. Document: {document}"
    ),
    "summarization": (
        "[{v}] Summarize the passage below in at most three key points. Passage: {passage}"
    ),
    "code": ("[{v}] Implement the function below. Return code only. Spec: {spec} Tests: {tests}"),
    "judge": (
        "[{v}] Score the result 0..1 against the rubric. Skill: {skill}. "
        "Reference: {reference}. Candidate: {candidate}"
    ),
}

_OWNERS = {
    "sql": "research",
    "extraction": "research",
    "summarization": "research",
    "code": "research",
    "judge": "research",
}
_PURPOSES = {
    "sql": "Text-to-SQL generation with schema-grounded exact-match evaluation.",
    "extraction": "Closed-schema field extraction with key-level scoring.",
    "summarization": "Key-point summarization with rubric scoring.",
    "code": "Function synthesis validated by unit tests.",
    "judge": "Blind candidate scoring against a reference (see blinding.py).",
}
_CHANGELOG: dict[str, list[str]] = {
    skill: [
        f"{PROMPT_VERSIONS[skill]}: initial frozen version (2026-10-07). No changes since freeze."
    ]
    for skill in PROMPT_VERSIONS
}

# Retired template texts, keyed version -> template. Populated when a version
# is superseded so the eval harness can still render (and compare) history.
_TEMPLATE_HISTORY: dict[str, dict[str, str]] = {}


def retired_versions() -> dict[str, dict[str, str]]:
    """Retired template texts (empty until a version is superseded)."""
    return {v: dict(t) for v, t in _TEMPLATE_HISTORY.items()}


@dataclass(frozen=True)
class PromptSpec:
    """Full registry entry for one production prompt."""

    skill: str
    version: str
    template_hash: str
    purpose: str
    input_schema: list[str]
    output_schema: str
    owner: str
    changelog: list[str] = field(default_factory=list)


def _template_fields(skill: str) -> list[str]:
    return sorted(
        {
            name
            for _, name, _, _ in string.Formatter().parse(_TEMPLATES[skill])
            if name is not None and name != "v"
        }
    )


def spec(skill: str) -> PromptSpec:
    """Registry spec (hash, schemas, owner, changelog)."""
    version = get_version(skill)
    digest = hashlib.sha256(_TEMPLATES[skill].encode()).hexdigest()[:16]
    return PromptSpec(
        skill=skill,
        version=version,
        template_hash=digest,
        purpose=_PURPOSES[skill],
        input_schema=_template_fields(skill),
        output_schema="skill-dependent free text (validated downstream)",
        owner=_OWNERS[skill],
        changelog=list(_CHANGELOG[skill]),
    )


def get_version(skill: str) -> str:
    """Prompt version for a skill (KeyError if unknown -> run fails)."""
    return PROMPT_VERSIONS[skill]


def render(skill: str, fields: dict[str, Any]) -> str:
    """Render a version-pinned prompt (KeyError on unknown skill/field)."""
    version = get_version(skill)
    return _TEMPLATES[skill].format(v=version, **fields)
