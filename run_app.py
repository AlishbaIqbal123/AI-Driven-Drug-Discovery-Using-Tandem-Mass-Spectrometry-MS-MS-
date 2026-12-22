"""
Single-command launcher for SpecElucidate AI.

Usage:
    python run_app.py
Then open http://127.0.0.1:8000 in your browser.
"""

from __future__ import annotations

import uvicorn


def main() -> None:
    print("=" * 68)
    print("  SpecElucidate AI — MS/MS Drug Discovery & Structure Elucidation")
    print("  Web UI:   http://127.0.0.1:8000")
    print("  API Docs: http://127.0.0.1:8000/docs")
    print("=" * 68)
    uvicorn.run("src.api.main:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    main()
