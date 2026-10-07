"""FastAPI application entry point (spec §7, §8).

Run with::

    uvicorn agentmarket.api.main:app
    # or
    python -m agentmarket.api.main
"""

from __future__ import annotations

import os

import uvicorn

from agentmarket.api.routes import create_app

app = create_app()


def main() -> None:
    """Run the API with uvicorn (development entry point)."""
    host = os.environ.get("AGENTMARKET_HOST", "0.0.0.0")
    port = int(os.environ.get("AGENTMARKET_PORT", "8000"))
    uvicorn.run("agentmarket.api.main:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
