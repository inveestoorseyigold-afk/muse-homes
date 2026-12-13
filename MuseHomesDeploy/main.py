"""Vercel's FastAPI entrypoint for the Muse Homes monorepo."""

from pathlib import Path
import sys

API_SOURCE = Path(__file__).resolve().parent / "apps" / "api" / "src"
sys.path.insert(0, str(API_SOURCE))

from muse_api.main import app  # noqa: E402
