"""Human approval audit log (append-only JSON Lines file)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import get_settings

ACTIONS = {"approve", "edit", "reject"}


def _path() -> Path:
    return Path(get_settings().audit_log_path)


def record(bridge_id: str, recommendation: str, action: str, reviewer: str, assumptions: list[str], note: str = "") -> dict:
    if action not in ACTIONS:
        raise ValueError(f"action must be one of {sorted(ACTIONS)}")
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "bridge_id": bridge_id,
        "recommendation": recommendation,
        "action": action,
        "reviewer": reviewer,
        "note": note,
        "assumptions": assumptions,
        "disclaimer": "Draft decision support, not an official MassDOT decision.",
    }
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(entry) + "\n")
    return entry


def list_entries(limit: int = 200) -> list[dict]:
    path = _path()
    if not path.exists():
        return []
    lines = path.read_text().splitlines()[-limit:]
    return [json.loads(line) for line in reversed(lines)]
