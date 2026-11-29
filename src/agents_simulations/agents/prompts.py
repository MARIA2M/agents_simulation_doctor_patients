# ahead_agent/prompts.py
# ─────────────────────────────────────────────
# Builds a system prompt from files on disk: base role + the doctor's style,
# and for the report, the doctor's scoring rubric.
# The profile decides what is loaded, not the model (1.6, 1.7).
# ─────────────────────────────────────────────

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from core.config import tool_prompts
from core.paths import PROMPTS_DIR, STYLES_DIR

SEPARATOR = "\n\n---\n\n"   # between fragments


# ── Composing a prompt  ────────────


def compose_prompt(config: Dict[str, Any], role: str) -> str:
    """The whole prompt for `doctor`, `patient` or `report`."""
    role_prompt = _read_prompts(PROMPTS_DIR / config["prompts"][role])

    # only the report scores, so only the report carries the scale
    rubrics = [
        _rubric_as_markdown(json.loads(_read_prompts(PROMPTS_DIR / name)))
        for name in _listed_files(config, "prompts", "doctor_rubric")
    ] if role == "report" else []

    # how the doctor talks: styles/<style>.md, chosen with --style. The report
    # needs no copy: it continues the doctor's conversation, style included
    style = [_read_prompts(STYLES_DIR / f"{config['style']}.md")] if role == "doctor" else []

    # a feature in `require` mode asks the doctor, in its prompt, to fill its argument
    asked = [_read_prompts(PROMPTS_DIR / name) for name in tool_prompts(config)] if role == "doctor" else []

    return SEPARATOR.join([role_prompt, *rubrics, *style, *asked])


def tool_reminder(config: Dict[str, Any]) -> str:
    """The same `require` request, sent again after every patient reply: in the
    system prompt alone, GLM mostly left the argument out (probe_tools.py)."""
    return "\n\n".join(_read_prompts(PROMPTS_DIR / name) for name in tool_prompts(config))


# ── The doctor's scale  ────────────

#     # Scale — beliefs about the illness (0–10)
#
#     Score what this person's life shows, not how they phrased it.
#
#     - Where words and conduct disagree, weigh the conduct.
RUBRIC_HEADER = """# Scale — {title} ({low}–{high})

{guidance}

{rules}"""

#     ## consequences — impact on their life
#     *0 = no effect at all · 10 = depends on others for daily functioning*
#
#       - 2 · Keeps every usual role and activity, with no adaptation.
#       - 8 · A major role is lost or substantially reduced.
#
#     Not the words they use.
RUBRIC_DIMENSION = """## {name} — {label}
*{low} = {low_text} · {high} = {high_text}*

{anchors}{note}"""

#     ## causes
#
#     Not scored. Record what they believe caused it, in their own terms.
RUBRIC_UNSCORED = """## {name}

Not scored. {text}"""


def _rubric_as_markdown(rubric: Dict[str, Any]) -> str:
    """One instrument's anchors, as the doctor reads them."""
    low, high = rubric["range"]

    blocks = [
        RUBRIC_HEADER.format(
            title=rubric["title"],
            low=low,
            high=high,
            guidance=rubric["guidance"],
            rules="\n".join(f"- {rule}" for rule in rubric.get("rules", [])),
        )
    ]

    for name, dimension in rubric["dimensions"].items():
        note = dimension.get("note")
        blocks.append(
            RUBRIC_DIMENSION.format(
                name=name,
                label=dimension["label"],
                low=low,
                high=high,
                low_text=dimension["low"],
                high_text=dimension["high"],
                anchors="\n".join(f"  - {score} · {text}" for score, text in dimension["anchors"]),
                note=f"\n\n{note}" if note else "",
            )
        )

    for name, text in (rubric.get("unscored") or {}).items():
        blocks.append(RUBRIC_UNSCORED.format(name=name, text=text))

    return "\n\n".join(blocks)


# ── Reading from disk ────────────────────────


def _listed_files(config: Dict[str, Any], block: str, role: str) -> list:
    """The file names the profile lists under `block` for this role."""
    return list((config.get(block) or {}).get(role) or [])


def _read_prompts(path: Path) -> str:
    if not path.exists():
        raise FileNotFoundError(f"Prompt file not found: {path}")
    return path.read_text().strip()
