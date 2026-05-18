from __future__ import annotations
from dataclasses import dataclass, field
from typing import Literal, Optional

CauseCategory = Literal[
    "biological", "behavioural", "psychological",
    "social", "medical", "chance", "unknown"
]


@dataclass
class ClassifiedCause:
    text: str
    category: CauseCategory


@dataclass
class CauseMatch:
    ground_truth: ClassifiedCause
    inferred: Optional[ClassifiedCause]  # None = no inferred cause was matched
    similarity: float                    # cosine similarity 0–1
    matched: bool                        # similarity >= MATCH_THRESHOLD


@dataclass
class CausesScore:
    # Always present
    inferred_causes: list[ClassifiedCause]
    category_diversity: float            # unique categories / total categories

    # Present when ground truth is supplied
    ground_truth_causes: list[ClassifiedCause] = field(default_factory=list)
    matches: list[CauseMatch] = field(default_factory=list)
    coverage_score: Optional[float] = None    # matched / ground truth count
    mean_similarity: Optional[float] = None  # mean cosine of matched pairs
    unmatched_inferred: list[ClassifiedCause] = field(default_factory=list)
