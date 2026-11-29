# core/readers.py

import json
import yaml
from pathlib import Path
from typing import Any, Dict, Optional

# ── Checks ─────────────────────────

def check_file(path: Path) -> None:
    """Fail if the file does not exist."""
    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")

def check_dict(data: Any, path: Path) -> Dict[str, Any]:
    """Fail if the YAML or JSON content is not a key: value mapping."""
    if not isinstance(data, dict):
        raise ValueError(f"Expected key: value pairs in {path}")
    return data

# ── Read ────────────────────────

def read_yaml(path: Path) -> Dict[str, Any]:
    check_file(path)
    return check_dict(yaml.safe_load(path.read_text()) or {}, path)

def read_json(path: Path) -> Dict[str, Any]:
    check_file(path)
    return check_dict(json.loads(path.read_text()), path)

def read_file(path: Path) -> str:
    check_file(path)
    return path.read_text()

def read_json_or_none(path: Path) -> Optional[Any]:
    """Whatever is there, or None: for the files of a finished run, where one
    that is missing or half-written is a state to show, not an error."""
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        return None

