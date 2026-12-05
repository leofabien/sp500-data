"""Shared helpers for the Team 3 S&P 500 data pipeline (runs inside GitHub Actions)."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
MANIFEST = DATA / "manifest.json"

# Browser-like UA for Wikipedia; SEC requires a descriptive UA with a contact.
WEB_UA = "Mozilla/5.0 (compatible; T3-Fintech-Student-Project/1.0)"
SEC_UA = os.environ.get("SEC_USER_AGENT") or "JCU Fintech Team3 student project (github.com/leofabien/sp500-data)"


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def update_manifest(section: str, payload: dict) -> None:
    """Merge one section (constituents / prices / fundamentals) into data/manifest.json."""
    manifest = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    payload = {"generated_at_utc": now_utc(), **payload}
    manifest[section] = payload
    manifest["last_updated_utc"] = now_utc()
    MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True))
