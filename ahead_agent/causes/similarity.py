from __future__ import annotations
import math
from .types import CauseMatch, ClassifiedCause

MATCH_THRESHOLD = 0.72  # cosine similarity required to count as a genuine match


# ─── Cosine similarity ────────────────────────────────────────────────────────

def cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(ai * bi for ai, bi in zip(a, b))
    norm_a = math.sqrt(sum(ai ** 2 for ai in a))
    norm_b = math.sqrt(sum(bi ** 2 for bi in b))
    denom = norm_a * norm_b
    return dot / denom if denom > 0 else 0.0


# ─── Pairwise similarity matrix ───────────────────────────────────────────────

def build_sim_matrix(
    gt_embeddings: list[list[float]],
    inf_embeddings: list[list[float]],
) -> list[list[float]]:
    return [
        [cosine_similarity(gt, inf) for inf in inf_embeddings]
        for gt in gt_embeddings
    ]


# ─── Greedy matching ──────────────────────────────────────────────────────────

def greedy_match(
    gt_causes: list[ClassifiedCause],
    inf_causes: list[ClassifiedCause],
    sim_matrix: list[list[float]],
) -> tuple[list[CauseMatch], list[ClassifiedCause]]:
    """
    For each ground-truth cause (in rank order) find the highest-similarity
    available inferred cause. Each inferred cause can only be matched once.
    Returns (matches, unmatched_inferred).
    """
    used_inf = set()
    matches: list[CauseMatch] = []

    for i, gt in enumerate(gt_causes):
        best_j, best_sim = -1, -1.0
        for j in range(len(inf_causes)):
            if j not in used_inf and sim_matrix[i][j] > best_sim:
                best_sim = sim_matrix[i][j]
                best_j = j

        if best_j >= 0:
            used_inf.add(best_j)
            matches.append(CauseMatch(
                ground_truth=gt,
                inferred=inf_causes[best_j],
                similarity=round(best_sim, 3),
                matched=best_sim >= MATCH_THRESHOLD,
            ))
        else:
            matches.append(CauseMatch(
                ground_truth=gt,
                inferred=None,
                similarity=0.0,
                matched=False,
            ))

    unmatched = [c for j, c in enumerate(inf_causes) if j not in used_inf]
    return matches, unmatched


# ─── Aggregate metrics ────────────────────────────────────────────────────────

def coverage_score(matches: list[CauseMatch]) -> float:
    if not matches:
        return 0.0
    return round(sum(1 for m in matches if m.matched) / len(matches), 3)


def mean_similarity(matches: list[CauseMatch]) -> float:
    paired = [m for m in matches if m.inferred is not None]
    if not paired:
        return 0.0
    return round(sum(m.similarity for m in paired) / len(paired), 3)
