# core/paths.py

import os
from datetime import datetime
from pathlib import Path
from typing import List, Optional

# ── Variables ──────────────────────

# main paths
PACKAGE_ROOT = Path(__file__).resolve().parents[1]   # src/agents_simulations/
REPO_ROOT = PACKAGE_ROOT.parents[1]                  # project root

# configs
CONFIG_DIR = REPO_ROOT / "configs"             # configs/<mode>.yaml

# inputs
PATIENTS_DIR = REPO_ROOT / "patients"          # patients/*.json
PROMPTS_DIR = REPO_ROOT / "prompts"            # prompts/*.md  (what the agent does)
STYLES_DIR = REPO_ROOT / "styles"              # styles/*.md   (how the agent talks)

# outputs: runs/<patient>_r<repeat>_<date>/, or the folder AHEAD_RUNS_DIR names,
# so each GREASY task writes straight into its own (make_greasy_tasks.sh)
RUNS_DIR = Path(os.environ.get("AHEAD_RUNS_DIR") or REPO_ROOT / "runs")

# the viewer
FRONTEND_DIR = REPO_ROOT / "replay_frontend"   # replay_frontend/index.html

# ── Functions ──────────────────────

def make_subdir(parent: Path, name: str) -> Path:
    """Create parent/<name>_<date>/ and return it. Two consultations started in the
    same second (parallel tasks: same patient, another arm) get -2, -3… instead
    of failing; mkdir is the lock, so two processes never take the same one."""
    stem = f"{name}_{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    for n in range(1, 100):
        path = parent / (stem if n == 1 else f"{stem}-{n}")
        try:
            path.mkdir(parents=True)
            return path
        except FileExistsError:
            continue
    raise FileExistsError(f"{parent / stem}: 99 runs started in the same second")

def finished_run(parent: Path, name: str) -> Optional[Path]:
    """The finished consultation parent/<name>_<date>/, if there is one: a GREASY
    restart reruns the whole task line, and without this its consultation ran twice
    (CLL-001 r6, 28-10). Finished = has its transcript.json, as in consultation_dirs."""
    found = sorted(parent.glob(f"{name}_*/transcript.json"))
    return found[0].parent if found else None

def consultation_dirs(runs_dir: Path) -> List[Path]:
    """Every finished consultation under runs_dir, at any depth: a batch, or an
    experiment made of several sessions' batches. The disk decides: a folder
    counts once it has its transcript.json, the first file a run writes."""
    return sorted(path.parent for path in runs_dir.glob("**/transcript.json"))
