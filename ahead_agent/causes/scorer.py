from __future__ import annotations
import requests
from ..config import OLLAMA_MODEL, OLLAMA_URL
from .embeddings import embedding_model_available, get_embeddings
from .similarity import (
    build_sim_matrix, coverage_score, greedy_match, mean_similarity
)
from .taxonomy import (
    CATEGORY_KEYS, build_classify_prompt, parse_category
)
from .types import CausesScore, ClassifiedCause
 
 
# ─── Classify a single cause via Ollama chat ─────────────────────────────────
 
def _classify_cause(cause: str) -> ClassifiedCause:
    res = requests.post(
        f"{OLLAMA_URL}/api/chat",
        json={
            "model": OLLAMA_MODEL,
            "messages": [{"role": "user", "content": build_classify_prompt(cause)}],
            "stream": False,
            "options": {"temperature": 0.0},
        },
        timeout=60,
    )
    res.raise_for_status()
    raw = res.json()["message"]["content"].strip()
    return ClassifiedCause(text=cause, category=parse_category(raw))
 
 
def _classify_all(causes: list[str | None]) -> list[ClassifiedCause]:
    return [_classify_cause(c) for c in causes if c]
 
 
# ─── Category diversity ───────────────────────────────────────────────────────
 
def _category_diversity(causes: list[ClassifiedCause]) -> float:
    if not causes:
        return 0.0
    unique = len({c.category for c in causes})
    return round(unique / len(CATEGORY_KEYS), 3)
 
 
# ─── Main entry point ─────────────────────────────────────────────────────────
 
def score_causes(
    inferred_raw: list[str | None],
    ground_truth: list[str] | None = None,
) -> CausesScore:
    """
    Score the causes item.
 
    Always returns:
      - inferred_causes: classified list
      - category_diversity: fraction of taxonomy categories covered
 
    When ground_truth is provided AND nomic-embed-text is available:
      - matches, coverage_score, mean_similarity, unmatched_inferred
 
    When ground_truth is provided but embeddings unavailable:
      - coverage_score via category overlap only
    """
    inferred = _classify_all(inferred_raw)
    base = CausesScore(
        inferred_causes=inferred,
        category_diversity=_category_diversity(inferred),
    )

    if not ground_truth:
        return base

    gt_classified = _classify_all(ground_truth)  # type: ignore[arg-type]
    base.ground_truth_causes = gt_classified

    if embedding_model_available():
        gt_texts = [c.text for c in gt_classified]
        inf_texts = [c.text for c in inferred]
        try:
            gt_vecs = get_embeddings(gt_texts)
            inf_vecs = get_embeddings(inf_texts)
            sim_matrix = build_sim_matrix(gt_vecs, inf_vecs)
            matches, unmatched = greedy_match(gt_classified, inferred, sim_matrix)
            base.matches = matches
            base.coverage_score = coverage_score(matches)
            base.mean_similarity = mean_similarity(matches)
            base.unmatched_inferred = unmatched
        except Exception as exc:
            print(f"  ⚠ Semantic similarity failed: {exc}")
            base.coverage_score = _category_coverage(gt_classified, inferred)
    else:
        base.coverage_score = _category_coverage(gt_classified, inferred)

    return base


def _category_coverage(gt: list[ClassifiedCause], inferred: list[ClassifiedCause]) -> float:
    if not gt:
        return 0.0
    gt_cats = {c.category for c in gt}
    inf_cats = {c.category for c in inferred}
    return round(len(gt_cats & inf_cats) / len(gt_cats), 3)