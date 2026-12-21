"""Settings kept in the user's own folder, never in the code."""

import json
import os
from pathlib import Path

DEFAULTS = {
    "api_key": "",
    "local_model": "qwen3:8b",
    "online_model": "claude-opus-5-5",
    # Only for inspecting a file the final PDF check refuses. Never set by the app.
    "skip_final_check": False,
}


def path() -> Path:
    custom = os.environ.get("ANONIMIZATOR_CONFIG")
    return Path(custom) if custom else Path.home() / ".anonimizator" / "config.json"


def load() -> dict:
    try:
        saved = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    return {key: saved.get(key) or default for key, default in DEFAULTS.items()}


def save(changes: dict) -> None:
    settings = {**load(), **changes}
    file = path()
    file.parent.mkdir(parents=True, exist_ok=True)
    # Created readable by this user only, since it holds the API key.
    descriptor = os.open(file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as out:
        json.dump(settings, out, ensure_ascii=False, indent=2)
