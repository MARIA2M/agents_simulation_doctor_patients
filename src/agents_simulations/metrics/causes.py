#!/usr/bin/env python3
# metrics/causes.py
# C13 — does the report find the causes the patient believes in? They are open
# text, so they are not scored on a scale. Rewritten from the previous version's
# ahead_agent/causes/ (scorer, similarity, taxonomy, embeddings):
#
#   1. classify   each cause, true and inferred, into one of seven categories, by
#                 the run's own model at temperature 0
#   2. match      each true cause, in order of importance, takes the most similar
#                 inferred cause still free (cosine of embeddings, every text with
#                 EMBED_PREFIX in front); a hit at MATCH_THRESHOLD or above
#   3. measure    coverage = true causes hit ÷ true causes; mean similarity of the
#                 pairs; category diversity of what the report gave
#
# With no embedding model the match falls back to categories (a true category also
# among the inferred ones counts as a hit), and `method` says so: one batch never
# carries a coverage computed two ways with nothing to tell them apart.
# MATCH_THRESHOLD comes from the previous version, which never justified it; it is
# checked here with the prefix (below). Threshold and prefix travel in the result,
# so a number is read with what made it.
#
# Needs the model server. Each run keeps its own causes.json, so a batch resumes.
#
#   python src/agents_simulations/metrics/causes.py --runs runs/<BATCH> [--patient CLL-001] [--embed nomic-embed-text]

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import argparse
import json
import math
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

from agents import llm
from agents.report import read_report
from core.metadata import who
from core.paths import PATIENTS_DIR, RUNS_DIR, consultation_dirs
from core.patients import load_patients
from core.readers import read_json_or_none
from metrics.ablation import reader_config

MATCH_THRESHOLD = 0.72
DEFAULT_EMBED = "nomic-embed-text"

# nomic-embed-text v1.5 (the HPC's :latest) needs a task prefix on every text: its
# model card, "the text prompt must include a task instruction prefix". Its paper
# puts "classification: " on both texts of a pair (Nussbaum et al. 2024, §5.2.1).
# Checked on 60 real pairs labelled by hand (runs/causes_check/, 30-10): with it,
# 0.72 agrees with the labels about as well as the best threshold (F1 0.88 against
# 0.90 at 0.73; AUC 0.94), so the threshold stays.
EMBED_PREFIX = "classification: "

# what each category covers, as the classifier reads it
CATEGORIES = {
    "biological": "Genetic predisposition, immune system failure, inherited traits, viral or bacterial infection",
    "behavioural": "Lifestyle choices, sexual behaviour, substance use, diet, risk-taking, not using protection",
    "psychological": "Chronic stress, anxiety, mental health, emotional trauma, grief",
    "social": "Relationships, workplace conditions, socioeconomic factors, exposure through others",
    "medical": "Previous medical treatment, healthcare failure, iatrogenic causes, delayed diagnosis",
    "chance": "Chance, bad luck, 'it only takes once', no specific identifiable cause",
    "unknown": "Patient does not know, cause unclear or unspecified",
}

# ── 1. Classify ────────────────────

def classify_prompt(cause: str) -> str:
    lines = "\n".join(f"- {key}: {text}" for key, text in CATEGORIES.items())
    return ("Classify the following reported cause of a chronic illness into exactly one category.\n\n"
            f'Cause: "{cause}"\n\nCategories:\n{lines}\n\n'
            "Respond ONLY with one word — the category key. Do not add any explanation.")

def category_in(reply: str) -> Optional[str]:
    """The category the reply names, or None. A small model may answer "Biological."
    or "Category: social", so one key contained in the reply is accepted."""
    cleaned = reply.strip().lower().replace("-", "").replace(" ", "")
    if cleaned in CATEGORIES:
        return cleaned
    found = [key for key in CATEGORIES if key in cleaned]
    return found[0] if len(found) == 1 else None

# a cause already classified in this process is not asked again: the profile's
# causes repeat in every run of a patient
CATEGORY_OF: Dict[str, Optional[str]] = {}

# The classifier is a measuring tool, not the application, so it runs without
# thinking: asked for one word at temperature 0, GLM thought until the 300 s
# timeout in every run of the first test (28-10). Declared in every result.
CLASSIFIER = {"think": False, "temperature": 0.0, "timeout_s": 120}

def category_of(cause: str, config: Dict[str, Any]) -> Optional[str]:
    """One cause's category from the run's own model, without thinking; None when
    the reply cannot be read or the call fails (the run goes on)."""
    model = config["llm"]["models"]["doctor"]
    client = llm.connect(config["llm"]["host"], CLASSIFIER["timeout_s"])
    try:
        response = client.chat(model=model, messages=[{"role": "user", "content": classify_prompt(cause)}],
                               think=CLASSIFIER["think"],
                               options={"temperature": CLASSIFIER["temperature"], "seed": config["llm"].get("seed"),
                                        "num_ctx": config["llm"]["num_ctx"]["doctor"]})
    except Exception as error:   # noqa: BLE001 — a cause left unclassified, counted, never a crash
        print(f"  could not classify {cause!r}: {type(error).__name__}: {error}")
        return None
    return category_in(response.message.content or "")

def classified(causes: List[str], config: Dict[str, Any], usage: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Each non-empty cause with its category (None when it could not be read)."""
    out = []
    for cause in (c.strip() for c in causes if c and c.strip()):
        if cause not in CATEGORY_OF:
            CATEGORY_OF[cause] = category_of(cause, config)
        out.append({"text": cause, "category": CATEGORY_OF[cause]})
    return out

# ── 2. Match ───────────────────────

def cosine(a: List[float], b: List[float]) -> float:
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return sum(x * y for x, y in zip(a, b)) / norm if norm else 0.0

def greedy_matches(similarity: List[List[float]], threshold: float = MATCH_THRESHOLD) -> List[Tuple[int, Optional[int], float, bool]]:
    """(true, inferred or None, similarity, hit) per true cause, in order of importance:
    each takes the most similar inferred cause no earlier one took."""
    taken, out = set(), []
    for row, values in enumerate(similarity):
        free = [(value, column) for column, value in enumerate(values) if column not in taken]
        if not free:
            out.append((row, None, 0.0, False))
            continue
        value, column = max(free)
        taken.add(column)
        out.append((row, column, round(value, 3), value >= threshold))
    return out

def embeddings(texts: List[str], config: Dict[str, Any], model: str) -> List[List[float]]:
    client = llm.connect(config["llm"]["host"], config["llm"]["request_timeout"])
    return [list(vector) for vector in client.embed(model=model, input=[EMBED_PREFIX + text for text in texts]).embeddings]

def embed_model_available(config: Dict[str, Any], model: str) -> bool:
    try:
        listed = llm.connect(config["llm"]["host"], 10).list().models
    except Exception:   # noqa: BLE001 — no server, no model: the caller falls back knowingly
        return False
    return any(str(entry.model).startswith(model) for entry in listed)

# ── 3. Measure ─────────────────────

def coverage_by_embeddings(truth: List[Dict], inferred: List[Dict], config, model) -> Dict[str, Any]:
    vectors = embeddings([c["text"] for c in truth + inferred], config, model)
    true_vectors, inferred_vectors = vectors[:len(truth)], vectors[len(truth):]
    matrix = [[cosine(t, i) for i in inferred_vectors] for t in true_vectors]
    matches = greedy_matches(matrix)
    paired = [m for m in matches if m[1] is not None]
    return {
        "method": "embeddings", "embed_model": model, "embed_prefix": EMBED_PREFIX, "threshold": MATCH_THRESHOLD,
        "coverage": round(sum(m[3] for m in matches) / len(matches), 3),
        "mean_similarity": round(sum(m[2] for m in paired) / len(paired), 3) if paired else None,
        "matches": [{"truth": truth[row]["text"], "inferred": None if column is None else inferred[column]["text"],
                     "similarity": value, "hit": hit} for row, column, value, hit in matches],
    }

def coverage_by_categories(truth: List[Dict], inferred: List[Dict]) -> Dict[str, Any]:
    """Far coarser: a true category also among the inferred ones counts as a hit."""
    true_categories = {c["category"] for c in truth if c["category"]}
    found = {c["category"] for c in inferred if c["category"]}
    return {"method": "categories", "embed_model": None, "threshold": None,
            "coverage": round(len(true_categories & found) / len(true_categories), 3) if true_categories else None,
            "mean_similarity": None, "matches": []}

def category_diversity(causes: List[Dict]) -> Optional[float]:
    """How much of the taxonomy the report's causes span."""
    seen = {c["category"] for c in causes if c["category"]}
    return round(len(seen) / len(CATEGORIES), 3) if seen else None

def consultation_causes(run_dir: Path, patient: Dict[str, Any], embed_model: str,
                        has_embeddings: bool) -> Optional[Dict[str, Any]]:
    """One report's causes against the profile's, or None with no report or no true causes."""
    meta = read_json_or_none(run_dir / "metadata.json") or {}
    patient_id, repeat = who(meta, run_dir.name)
    report, _ = read_report(run_dir, patient_id)
    true_causes = [c for c in ((patient.get("belief_profile") or {}).get("b_ipq") or {}).get("causes") or [] if c]
    if report is None or not true_causes:
        return None
    config, usage = reader_config(meta), []
    truth, inferred = classified(true_causes, config, usage), classified(report.causes, config, usage)
    if not inferred:
        match = {"method": "none inferred", "embed_model": None, "threshold": None, "coverage": 0.0,
                 "mean_similarity": None, "matches": []}
    elif has_embeddings:
        match = coverage_by_embeddings(truth, inferred, config, embed_model)
    else:
        match = coverage_by_categories(truth, inferred)
    return {"run": run_dir.name, "patient_id": patient_id, "repeat": repeat, "classifier": CLASSIFIER,
            "truth": truth, "inferred": inferred, "category_diversity": category_diversity(inferred),
            **match, "unclassified": sum(1 for c in truth + inferred if c["category"] is None), "usage": usage}

# ── Every consultation ─────────────

def run_causes(runs_dir: Path, patients: Dict[str, Any], embed_model: str, only_patient: str = "",
               only_run: str = "") -> None:
    dirs = consultation_dirs(runs_dir)
    if not dirs:
        return
    config = reader_config(read_json_or_none(dirs[0] / "metadata.json") or {})
    # a server just started may not answer yet: asked too soon, the embeddings
    # would look missing and every run would fall back to categories
    llm.wait_for_server(llm.connect(config["llm"]["host"], config["llm"]["request_timeout"]))
    has_embeddings = embed_model_available(config, embed_model)
    print(f"  embeddings: {embed_model if has_embeddings else 'not available, matching by categories'}")
    for run_dir in dirs:
        patient_id, _ = who(read_json_or_none(run_dir / "metadata.json") or {}, run_dir.name)
        if (only_patient and patient_id != only_patient) or (only_run and run_dir.name != only_run):
            continue
        if patient_id not in patients or (run_dir / "causes.json").exists():
            continue
        result = consultation_causes(run_dir, patients[patient_id], embed_model, has_embeddings)
        if result is not None:
            (run_dir / "causes.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
            print(f"  {run_dir.name}: coverage {result['coverage']} ({result['method']})")

def causes_summary(runs_dir: Path) -> Dict[str, Any]:
    results = [r for r in (read_json_or_none(d / "causes.json") for d in consultation_dirs(runs_dir)) if r]
    mean_of = lambda values: round(sum(values) / len(values), 3) if values else None
    return {"method": "C13: causes classified by the run's model, matched by embeddings (or categories)",
            "consultations": len(results), "methods": dict(Counter(r["method"] for r in results)),
            # a causes.json from before 30-10 has no prefix: redo it, never mix the two
            "embed_prefixes": dict(Counter(str(r.get("embed_prefix")) for r in results if r["method"] == "embeddings")),
            "threshold": MATCH_THRESHOLD,
            "coverage": mean_of([r["coverage"] for r in results if r["coverage"] is not None]),
            "mean_similarity": mean_of([r["mean_similarity"] for r in results if r["mean_similarity"] is not None]),
            "category_diversity": mean_of([r["category_diversity"] for r in results if r["category_diversity"] is not None]),
            "unclassified": sum(r["unclassified"] for r in results)}

def main() -> None:
    parser = argparse.ArgumentParser(description="C13: the report's causes against the profile's (needs the model server)")
    parser.add_argument("--runs", default=str(RUNS_DIR), help=f"Default: {RUNS_DIR}")
    parser.add_argument("--patient", default="", help="only this patient's consultations (one GREASY task each)")
    parser.add_argument("--embed", default=DEFAULT_EMBED, help=f"embedding model. Default: {DEFAULT_EMBED}")
    parser.add_argument("--run", default="", help="only this run (one GREASY task each)")
    parser.add_argument("--summary", action="store_true", help="only summarise what is on disk; no model")
    args = parser.parse_args()
    runs_dir = Path(args.runs)
    if not args.summary:
        run_causes(runs_dir, load_patients([str(PATIENTS_DIR)]), args.embed, args.patient, args.run)
        if args.run:
            return   # one run of many: the summary is written once, by evaluate_batch.sh
    summary = causes_summary(runs_dir)
    print(f"{summary['consultations']} consultations · methods {summary['methods']} · prefixes {summary['embed_prefixes']}"
          f" · coverage {summary['coverage']} · mean similarity {summary['mean_similarity']}"
          f" · category diversity {summary['category_diversity']} · unclassified causes {summary['unclassified']}"
          f" · threshold {summary['threshold']} (checked with the prefix on 60 labelled pairs)")
    path = runs_dir / "causes.json"
    path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    print(f"  written: {path}")


if __name__ == "__main__":
    main()
