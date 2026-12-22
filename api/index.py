"""Vercel Python serverless ASGI entrypoint for SpecElucidate AI."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.api.main import app  # noqa: E402, F401
