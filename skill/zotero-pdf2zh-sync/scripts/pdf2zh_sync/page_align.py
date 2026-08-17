from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
from statistics import mean
from typing import Sequence

from .fingerprint import PageFingerprint


GAP_PENALTY = 0.32
MIN_PAIR_SCORE = 0.24
STRONG_PAIR_SCORE = 0.46


@dataclass(frozen=True)
class PagePair:
    source: int
    target: int
    score: float
    evidence: tuple[str, ...]


@dataclass(frozen=True)
class PageAlignment:
    pairs: tuple[PagePair, ...]
    source_unmatched: tuple[int, ...]
    target_unmatched: tuple[int, ...]
    confidence: float
    identity_verified: bool
    reasons: tuple[str, ...]


def _jaccard(left: Sequence[str], right: Sequence[str]) -> float:
    a, b = set(left), set(right)
    if not a and not b:
        return 0.0
    return len(a & b) / len(a | b)


def page_similarity(source: PageFingerprint, target: PageFingerprint) -> tuple[float, tuple[str, ...]]:
    if source.text_hash and source.text_hash == target.text_hash:
        return 1.0, ("identical normalized text",)
    token_score = _jaccard(source.tokens, target.tokens)
    anchor_score = _jaccard(source.anchors, target.anchors)
    number_score = _jaccard(source.numbers, target.numbers)
    sequence_score = SequenceMatcher(None, source.normalized_text, target.normalized_text, autojunk=False).ratio()
    source_ratio = source.width / max(source.height, 1.0)
    target_ratio = target.width / max(target.height, 1.0)
    geometry_score = 1.0 if abs(source_ratio - target_ratio) < 0.08 else 0.75 if abs(source_ratio / 2.0 - target_ratio) < 0.08 else 0.0
    score = 0.34 * token_score + 0.32 * anchor_score + 0.13 * number_score + 0.16 * sequence_score + 0.05 * geometry_score
    evidence = []
    if anchor_score:
        evidence.append(f"anchor overlap {anchor_score:.2f}")
    if number_score:
        evidence.append(f"numeric overlap {number_score:.2f}")
    if token_score:
        evidence.append(f"token overlap {token_score:.2f}")
    if geometry_score:
        evidence.append("compatible page geometry")
    return min(1.0, score), tuple(evidence)


def align_pages(source: Sequence[PageFingerprint], target: Sequence[PageFingerprint]) -> PageAlignment:
    rows, cols = len(source), len(target)
    scores = [[0.0] * (cols + 1) for _ in range(rows + 1)]
    moves = [[""] * (cols + 1) for _ in range(rows + 1)]
    similarities: dict[tuple[int, int], tuple[float, tuple[str, ...]]] = {}
    for i in range(1, rows + 1):
        scores[i][0] = scores[i - 1][0] - GAP_PENALTY
        moves[i][0] = "source-gap"
    for j in range(1, cols + 1):
        scores[0][j] = scores[0][j - 1] - GAP_PENALTY
        moves[0][j] = "target-gap"
    for i in range(1, rows + 1):
        for j in range(1, cols + 1):
            similarity = page_similarity(source[i - 1], target[j - 1])
            similarities[(i - 1, j - 1)] = similarity
            choices = (
                (scores[i - 1][j - 1] + similarity[0], "match"),
                (scores[i - 1][j] - GAP_PENALTY, "source-gap"),
                (scores[i][j - 1] - GAP_PENALTY, "target-gap"),
            )
            scores[i][j], moves[i][j] = max(choices, key=lambda choice: choice[0])

    matched: list[PagePair] = []
    source_unmatched: set[int] = set()
    target_unmatched: set[int] = set()
    i, j = rows, cols
    while i or j:
        move = moves[i][j]
        if move == "match":
            pair_score, evidence = similarities[(i - 1, j - 1)]
            if pair_score >= MIN_PAIR_SCORE:
                matched.append(PagePair(i - 1, j - 1, pair_score, evidence))
            else:
                source_unmatched.add(i - 1)
                target_unmatched.add(j - 1)
            i -= 1
            j -= 1
        elif move == "source-gap":
            source_unmatched.add(i - 1)
            i -= 1
        elif move == "target-gap":
            target_unmatched.add(j - 1)
            j -= 1
        elif i:
            source_unmatched.add(i - 1)
            i -= 1
        else:
            target_unmatched.add(j - 1)
            j -= 1
    matched.reverse()

    pair_scores = [pair.score for pair in matched]
    confidence = mean(pair_scores) if pair_scores else 0.0
    strong = [pair for pair in matched if pair.score >= STRONG_PAIR_SCORE]
    shorter = min(rows, cols)
    coverage = len(strong) / shorter if shorter else 0.0
    identity_verified = bool(strong) and confidence >= 0.46 and (coverage >= 0.5 or (shorter == 1 and confidence >= 0.7))
    reasons = []
    if identity_verified:
        reasons.append(f"{len(strong)} strong page pair(s), coverage {coverage:.2f}")
    else:
        reasons.append(f"insufficient shared page evidence: {len(strong)} strong pair(s), confidence {confidence:.2f}")
    if source_unmatched or target_unmatched:
        reasons.append(f"gaps retained: source {len(source_unmatched)}, target {len(target_unmatched)}")
    return PageAlignment(
        pairs=tuple(matched),
        source_unmatched=tuple(sorted(source_unmatched)),
        target_unmatched=tuple(sorted(target_unmatched)),
        confidence=confidence,
        identity_verified=identity_verified,
        reasons=tuple(reasons),
    )
