"""Prompt/version registry: SQL-v1, EXTRACTION-v1, SUMMARY-v1, CODE-v1, JUDGE-v1.

Versions are frozen strings rendered into run manifests, event logs, and
result records. A run fails on unknown skill. Prompts are NEVER tuned on
pilot outputs (changing them requires a new version + re-freeze).
"""

from __future__ import annotations

from typing import Any

PROMPT_VERSIONS = {
    "sql": "SQL-v1",
    "extraction": "EXTRACTION-v1",
    "summarization": "SUMMARY-v1",
    "code": "CODE-v1",
    "judge": "JUDGE-v1",
}

_TEMPLATES = {
    "sql": ("[{v}] Answer with SQL only. Table info: {table}. Question: {question} "
            "Return rows as JSON list."),
    "extraction": ("[{v}] Extract the requested fields from the document below. "
                   "Return strict JSON. Document: {document}"),
    "summarization": ("[{v}] Summarize the passage below in at most three key "
                      "points. Passage: {passage}"),
    "code": ("[{v}] Implement the function below. Return code only. Spec: {spec} "
             "Tests: {tests}"),
    "judge": ("[{v}] Score the result 0..1 against the rubric. Skill: {skill}. "
              "Reference: {reference}. Candidate: {candidate}"),
}


def get_version(skill: str) -> str:
    """Prompt version for a skill (KeyError if unknown -> run fails)."""
    return PROMPT_VERSIONS[skill]


def render(skill: str, fields: dict[str, Any]) -> str:
    """Render a version-pinned prompt (KeyError on unknown skill/field)."""
    version = get_version(skill)
    return _TEMPLATES[skill].format(v=version, **fields)
