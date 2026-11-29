# core/metadata.py
# What one consultation was made of, written next to it as metadata.json.
# One function per block: to record something new, add a function and its key
# in build_metadata.

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Tuple

from core.config import coverage_mode, load_styles, takes_notes, tool_prompts

# ── Blocks ─────────────────────────

def run_info(outdir: Path) -> Dict[str, Any]:
    """The run is named after its folder, e.g. HIV-001_r1_20261002-153012."""
    return {
        "name": outdir.name,
        "started_at": datetime.now().isoformat(timespec="seconds"),
    }

def execution_info(mode: str) -> Dict[str, Any]:
    return {"mode": mode}

def llm_info(config: Dict[str, Any]) -> Dict[str, Any]:
    return dict(config["llm"])

def style_info(config: Dict[str, Any]) -> Dict[str, Any]:
    """The doctor's style, with how styles/styles.yaml describes it."""
    style = load_styles()[config["style"]]
    return {"name": config["style"], "label": style["label"], "role": style["role"]}

def prompts_info(config: Dict[str, Any]) -> Dict[str, Any]:
    """The prompt file of each role, e.g. patient: PATIENT_v1.md. Runs before
    2026-10-26 have no such block."""
    return dict(config["prompts"])

def features_info(config: Dict[str, Any]) -> Dict[str, Any]:
    """The design features as the consultation ran them, defaults included: a
    config with no features block runs with coverage_hint off and no notes.
    Runs before 2026-10-27 have no such block. With a feature in `require` mode,
    also the prompt files it added (prompts/TOOL_*), so a new text is a new arm;
    without one the block stays as it was, and so do the arms already run."""
    features = {"coverage_hint": coverage_mode(config), "working_notes": takes_notes(config)}
    if tool_prompts(config):
        features["tool_prompts"] = tool_prompts(config)
    return features

def consultation_info(name: str, patient: Dict[str, Any], repeat: int) -> Dict[str, Any]:
    disease = patient["disease_profile"]
    demographics = disease["demographics"]
    return {
        "patient": name,
        "repeat": repeat,
        "diagnosis": disease["diagnosis"],
        "age": demographics["age"],
        "gender": demographics["gender"],
    }

# ── Build, show and write ──────────

def build_metadata(config: Dict[str, Any], mode: str, name: str,
                   patient: Dict[str, Any], repeat: int, outdir: Path) -> Dict[str, Any]:
    return {
        "run": run_info(outdir),
        "execution": execution_info(mode),
        "llm": llm_info(config),
        "style": style_info(config),
        "prompts": prompts_info(config),
        "features": features_info(config),
        "consultation": consultation_info(name, patient, repeat),
    }

def print_header(meta: Dict[str, Any]) -> None:
    print("═" * 62)
    print("  AHEAD consultation")
    for block, values in meta.items():
        print(f"  {block}")
        for key, value in values.items():
            print(f"    {key:<15}: {value}")
    print("═" * 62)

def write_metadata(meta: Dict[str, Any], outdir: Path) -> Path:
    path = outdir / "metadata.json"
    path.write_text(json.dumps(meta, indent=2) + "\n")
    return path

# ── Read back ──────────────────────

# what make_subdir names a run: <patient>_r<repeat>_<YYYYmmdd-HHMMSS>
RUN_NAME = re.compile(r"^(?P<patient>.+)_r(?P<repeat>\d+)_\d{8}-\d{6}(?:-\d+)?$")   # -2: same second

def who(meta: Dict[str, Any], run_name: str) -> Tuple[str, int]:
    """Patient and repeat of a finished run: from its metadata, else its folder name."""
    consultation = meta.get("consultation") or {}
    if consultation.get("patient"):
        return consultation["patient"], int(consultation.get("repeat") or 1)
    match = RUN_NAME.match(run_name)
    return (match["patient"], int(match["repeat"])) if match else (run_name, 1)

def arm(meta: Dict[str, Any]) -> Dict[str, Any]:
    """What a run was made under. Only repeats of the same arm are comparable:
    temperature and num_ctx are in it because runs before 2026-10-14 sent
    none, the prompt files because runs before 2026-10-26 record none, and the
    features because runs before 2026-10-27 record none. The patient, the
    repeat and the seed are not: they change within one arm."""
    llm = meta.get("llm") or {}
    models = llm.get("models") or {}
    return {
        "style": (meta.get("style") or {}).get("name"),
        "mode": (meta.get("execution") or {}).get("mode"),
        "doctor": models.get("doctor"),
        "patient": models.get("patient"),
        "temperature": llm.get("temperature"),
        "num_ctx": llm.get("num_ctx"),
        "prompts": meta.get("prompts"),
        "features": meta.get("features"),
    }

def arm_key(meta: Dict[str, Any]) -> str:
    """The arm as one string, to group runs by."""
    return json.dumps(arm(meta), sort_keys=True)
