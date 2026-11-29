# core/patients.py
# The patients of a run: the paths given on the command line, checked and loaded.

from pathlib import Path
from typing import Any, Dict, List

from core.readers import read_json

# BMQ items score 1–5, so a subscale's maximum over 5 is its number of items
BMQ_MAXIMUM = {
    "specific_necessity": 25,
    "specific_concerns": 25,
    "general_harm": 20,
    "general_overuse": 20,
}

# ── Validation ─────────────────────

def check_patients(files: List[Path], paths: List[str]) -> List[Path]:
    """ """
    if not files:
        raise FileNotFoundError(f"No JSON files in: {', '.join(paths)}")
    names = [path.stem for path in files]
    repeated = sorted({name for name in names if names.count(name) > 1})
    if repeated:
        raise ValueError(f"Patients given more than once: {', '.join(repeated)}")
    return files

def check_bmq_maximum(subscale: str, maximum: int, path: Path) -> None:
    """Fail on a maximum that is not this subscale's: it would mean another item count."""
    if maximum != BMQ_MAXIMUM.get(subscale):
        raise ValueError(
            f"{path.name}: BMQ {subscale} is out of {maximum}, expected {BMQ_MAXIMUM.get(subscale)}"
        )

# ── BMQ ────────────────────────────

def rescale_bmq(subscale: str, value: Any, path: Path) -> Any:
    """"23/25" → 4.6: the sum over the subscale's items, as their mean on 1–5."""
    if not isinstance(value, str):
        return value
    total, maximum = (int(part) for part in value.split("/"))
    check_bmq_maximum(subscale, maximum, path)
    return round(total / (maximum / 5), 2)

# ── Patients ───────────────────────

def expand_paths(paths: List[str]) -> List[Path]:
    """ """
    files = []
    for path in map(Path, paths):
        files += path.glob("*.json") if path.is_dir() else [path]
    return files

def read_patient(path: Path) -> Dict[str, Any]:
    """The patient file, with its BMQ on the 1–5 scale."""
    patient = read_json(path)
    bmq = (patient.get("belief_profile") or {}).get("bmq") or {}
    for subscale, value in bmq.items():
        bmq[subscale] = rescale_bmq(subscale, value, path)
    return patient

def load_patients(paths: List[str]) -> Dict[str, Dict[str, Any]]:
    """ """
    files = check_patients(expand_paths(paths), paths)
    return {path.stem: read_patient(path) for path in sorted(files)}
