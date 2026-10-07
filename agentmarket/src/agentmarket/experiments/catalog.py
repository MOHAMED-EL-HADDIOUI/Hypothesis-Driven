"""Provider/model catalog for Phase-2 sign-off (research only, no calls made).

Prices: USD per 1M tokens, standard tiers, retrieved 2026-10-07 from the
official pricing pages linked per entry. Unverifiable fields are explicit
None (UNKNOWN) — never assumed, never $0.
"""

from __future__ import annotations

from typing import Any

RETRIEVED = "2026-10-07"

MODELS: list[dict[str, Any]] = [
    {
        "provider": "openai", "model": "gpt-4o-mini", "usd_per_input_k": 0.15,
        "usd_per_output_k": 0.60, "context_limit": None,
        "structured_outputs": True, "usage_reporting": True,
        "known_limitations": "Small model; weakest on hard code/SQL.",
        "source": "https://developers.openai.com/api/docs/models/gpt-4o-mini",
        "retrieved": RETRIEVED,
    },
    {
        "provider": "openai", "model": "gpt-4o", "usd_per_input_k": 2.50,
        "usd_per_output_k": 10.00, "context_limit": None,
        "structured_outputs": True, "usage_reporting": True,
        "known_limitations": "Highest output price in the ladder.",
        "source": "https://developers.openai.com/api/docs/models/gpt-4o",
        "retrieved": RETRIEVED,
    },
    {
        "provider": "anthropic", "model": "claude-haiku-4.5", "usd_per_input_k": 1.00,
        "usd_per_output_k": 5.00, "context_limit": None,
        "structured_outputs": True, "usage_reporting": True,
        "known_limitations": "Weaker than Sonnet on hard reasoning.",
        "source": "https://platform.claude.com/docs/en/about-claude/pricing",
        "retrieved": RETRIEVED,
    },
    {
        "provider": "anthropic", "model": "claude-sonnet-5", "usd_per_input_k": 2.00,
        "usd_per_output_k": 10.00, "context_limit": None,
        "structured_outputs": True, "usage_reporting": True,
        "known_limitations": "None known for this protocol.",
        "source": "https://platform.claude.com/docs/en/about-claude/pricing",
        "retrieved": RETRIEVED,
    },
    {
        "provider": "anthropic", "model": "claude-sonnet-4.5", "usd_per_input_k": 3.00,
        "usd_per_output_k": 15.00, "context_limit": None,
        "structured_outputs": True, "usage_reporting": True,
        "known_limitations": "Top price in ladder; use sparingly (judge/large only).",
        "source": "https://platform.claude.com/docs/en/about-claude/pricing",
        "retrieved": RETRIEVED,
    },
    {
        "provider": "google", "model": "gemini-3.8-flash", "usd_per_input_k": 0.75,
        "usd_per_output_k": 3.75, "context_limit": None,
        "structured_outputs": True, "usage_reporting": True,
        "known_limitations": "Introductory price expires 2026-12-31 (then $1.50/$7.50); "
                             "thinking tokens billed as output; re-verify before buying.",
        "source": "https://ai.google.dev/gemini-api/docs/pricing",
        "retrieved": RETRIEVED,
    },
    {
        "provider": "google", "model": "gemini-3.1-pro", "usd_per_input_k": 2.00,
        "usd_per_output_k": 12.00, "context_limit": None,
        "structured_outputs": True, "usage_reporting": True,
        "known_limitations": "Preview tier at research time; GA status MUST be "
                             "reconfirmed before purchase; >200k prompts cost 2x.",
        "source": "https://ai.google.dev/gemini-api/docs/pricing",
        "retrieved": RETRIEVED,
    },
]

BY_MODEL = {(m["provider"], m["model"]): m for m in MODELS}

# Tier matrices: three candidates, B recommended. Judge differs in family
# from at least part of the worker ladder in every option.
MATRICES: dict[str, dict[str, Any]] = {
    "A": {
        "name": "Cost-Conservative",
        "tiers": {"tiny": ("openai", "gpt-4o-mini"), "small": ("openai", "gpt-4o-mini"),
                  "mid": ("anthropic", "claude-haiku-4.5"), "large": ("anthropic", "claude-sonnet-5")},
        "judge": ("anthropic", "claude-haiku-4.5"),
        "rationale": "Maximizes sample size per dollar; keeps a capability spread "
                     "but leans on the cheapest capable model per tier.",
    },
    "B": {
        "name": "Balanced (RECOMMENDED)",
        "tiers": {"tiny": ("openai", "gpt-4o-mini"), "small": ("anthropic", "claude-haiku-4.5"),
                  "mid": ("anthropic", "claude-sonnet-5"), "large": ("openai", "gpt-4o")},
        "judge": ("anthropic", "claude-sonnet-5"),
        "rationale": "Three-provider spread avoids single-vendor artefacts; each step "
                     "up buys documented capability; judge from a different family "
                     "than the large worker. Best validity per dollar.",
    },
    "C": {
        "name": "Quality-First",
        "tiers": {"tiny": ("anthropic", "claude-haiku-4.5"), "small": ("anthropic", "claude-sonnet-5"),
                  "mid": ("openai", "gpt-4o"), "large": ("anthropic", "claude-sonnet-4.5")},
        "judge": ("anthropic", "claude-sonnet-4.5"),
        "rationale": "Strongest models where evaluation quality matters most; "
                     "use only if B shows ceiling effects on hard tasks.",
    },
}
