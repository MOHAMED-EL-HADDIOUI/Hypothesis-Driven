"""Credential resolution: environment / secret manager ONLY.

Forbidden: YAML, source, result artifacts, logs, manifests. Values are never
logged, never included in exceptions, never serialized.
"""

from __future__ import annotations

import os


class MissingCredentialError(Exception):
    """Named credential is absent (message carries the NAME only)."""


_VARS = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY",
         "google": "GOOGLE_API_KEY"}


def get_api_key(provider: str) -> str:
    """Resolve a provider key from the environment (var NAME only in errors)."""
    var = _VARS.get(provider)
    if var is None:
        raise MissingCredentialError(f"unknown provider {provider}")
    value = os.environ.get(var, "")
    if not value:
        raise MissingCredentialError(f"missing credential: {var} is not set")
    return value
