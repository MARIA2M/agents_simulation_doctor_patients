# core/config.py

from typing import Any, Dict, List

from core.readers import read_yaml
from core.paths import CONFIG_DIR, STYLES_DIR

MODES = ("local", "hpc")
DEFAULT_STYLE = "warm_empathic"   # the reference condition, see styles/README.md

# ── Dimensions ─────────────────────────

# Illness Perception (B-IPQ)
BIPQ_DIMENSIONS: List[str] = [
    "consequences",
    "timeline",
    "personal_control",
    "treatment_control",
    "identity",
    "concern",
    "coherence",
    "emotional_response",
]

# Treatment Beliefs (BMQ)
BMQ_SUBSCALES: List[str] = [
    "specific_necessity",
    "specific_concerns",
    "general_harm",
    "general_overuse",
]

CAUSES_DIMENSION = "causes"

# ── Validation ─────────────────────────

def check_mode(execution: str) -> str:
    """Fail if the execution mode is not one of MODES."""
    if execution not in MODES:
        raise ValueError(f"Unknown mode '{execution}'. Use one of: {MODES}")
    return execution

def check_style(style: str) -> str:
    """Fail if the style is not one of styles/styles.yaml."""
    styles = load_styles()
    if style not in styles:
        raise ValueError(f"Unknown style '{style}'. Use one of: {tuple(styles)}")
    return style

# ── Styles ─────────────────────────

def load_styles() -> Dict[str, Any]:
    """The registry of doctor styles: name → label, role, markers, hypotheses."""
    return read_yaml(STYLES_DIR / "styles.yaml")["styles"]

# ── Features ───────────────────────

def coverage_mode(config: Dict[str, Any]) -> str:
    """ """
    return (config.get("features") or {}).get("coverage_hint", "off")

def takes_notes(config: Dict[str, Any]) -> bool:
    """ """
    return (config.get("features") or {}).get("working_notes", False)

def shows_coverage(config: Dict[str, Any]) -> bool:
    """The doctor has the `covered` argument and hears back what is still open."""
    return coverage_mode(config) in ("show", "require")

def requires(config: Dict[str, Any], feature: str) -> bool:
    """`require`: the feature's argument must be filled on every call. Added on
    28-10 because, left optional, GLM never filled `covered` nor `notes`."""
    return (config.get("features") or {}).get(feature) == "require"

# what `require` asks the doctor, one file per feature (prompts/): in its prompt
# and again after every patient reply. probe_tools.py: required in the schema
# alone, 0 of 5; asked in the system prompt only, 0–4 of 5 depending on the run.
# A new text gets a new name (v1: system prompt only, 28-10).
TOOL_PROMPTS = {"coverage_hint": "TOOL_COVERED_v2.md", "working_notes": "TOOL_NOTES_v2.md"}

def tool_prompts(config: Dict[str, Any]) -> List[str]:
    """The prompt files of the features this config requires, in a fixed order."""
    return [name for feature, name in TOOL_PROMPTS.items() if requires(config, feature)]

# ── Run config ─────────────────────

def load_config(execution: str = "local", style: str = DEFAULT_STYLE) -> Dict[str, Any]:
    """ """
    config = read_yaml(CONFIG_DIR / f"{check_mode(execution)}.yaml")
    config["style"] = check_style(style)
    return config

# each call of a consultation adds its number to the seed (agents/llm.py), so
# repeats start this far apart and never share a seed: a consultation makes
# about 2 × max_turns + report_attempts calls
SEEDS_PER_REPEAT = 1000

def seeded(config: Dict[str, Any], repeat: int) -> Dict[str, Any]:
    """The config of one repeat: seed + 1000 × (repeat − 1)."""
    seed = config["llm"].get("seed")
    if seed is None:
        return config
    return {**config, "llm": {**config["llm"], "seed": seed + SEEDS_PER_REPEAT * (repeat - 1)}}



















# Subconfing
# def load_execution(execution: str = "local") -> Dict[str, Any]:
#     return read_yaml(EXECUTIONS_DIR / f"{check_mode(execution)}.yaml")

# def load_profile(name: str) -> Dict[str, Any]:
#     return read_yaml(PROFILES_DIR / f"{name}.yaml")

# def load_prompt(name: str) -> str:
#     return read_file(PROMPTS_DIR / f"{name}.md")


# # Config main
# def load_config(args: Namespace) -> Dict[str, Any]:
#     return {
#         "execution": load_execution(args.execution_mode),
#         # "profile":   load_profile(args.profile),
#         # "prompt":    load_prompt(args.prompt),
#     }
