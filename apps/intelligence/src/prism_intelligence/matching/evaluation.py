"""Honest matching benchmark metrics with explicit denominators."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class CaseOutcome:
    case_id: str
    kind: str
    split: str
    truth_id: str | None
    expect_status: str
    expect_auto: bool
    selected_id: str | None
    result_status: str
    auto_matched: bool
    top3_ids: list[str] = field(default_factory=list)


@dataclass
class MatchingMetrics:
    """All rates document their denominators in `notes` and raw counts."""

    cases_total: int = 0
    cases_with_truth: int = 0
    top1_correct: int = 0
    top3_correct: int = 0
    correct_auto_match: int = 0
    incorrect_auto_match: int = 0
    correct_abstention: int = 0
    incorrect_abstention: int = 0
    status_match: int = 0
    status_labeled: int = 0
    hard_rule_violations: int = 0
    notes: dict[str, str] = field(default_factory=dict)

    @property
    def top1_accuracy(self) -> float:
        d = self.cases_with_truth
        return self.top1_correct / d if d else 0.0

    @property
    def top3_recall(self) -> float:
        d = self.cases_with_truth
        return self.top3_correct / d if d else 0.0

    @property
    def automated_precision(self) -> float:
        d = self.correct_auto_match + self.incorrect_auto_match
        return self.correct_auto_match / d if d else 1.0

    @property
    def automated_coverage(self) -> float:
        """TP_auto / (TP_auto + FN_abstain) — cases that expected auto and had truth."""
        eligible = self.correct_auto_match + self.incorrect_abstention
        return self.correct_auto_match / eligible if eligible else 0.0

    @property
    def auto_decision_rate(self) -> float:
        d = self.cases_total
        auto_n = self.correct_auto_match + self.incorrect_auto_match
        return auto_n / d if d else 0.0

    @property
    def ambiguity_detection_accuracy(self) -> float:
        d = self.status_labeled
        return self.status_match / d if d else 0.0

    def to_dict(self) -> dict[str, Any]:
        self.notes = {
            "top1_accuracy_denominator": "cases_with_truth_id",
            "top3_recall_denominator": "cases_with_truth_id",
            "automated_precision_denominator": "correct_auto_match + incorrect_auto_match",
            "automated_coverage_denominator": "correct_auto_match + incorrect_abstention (expect_auto & truth)",
            "auto_decision_rate_denominator": "cases_total",
            "ambiguity_detection_denominator": "cases with expect_status in ambiguous|conflict|out_of_catalog",
            "correct_abstention": "not auto & (expect not auto or expect ambiguous/ooc status)",
            "incorrect_abstention": "not auto but expect_auto with truth",
        }
        return {
            "cases_total": self.cases_total,
            "cases_with_truth": self.cases_with_truth,
            "top1_accuracy": round(self.top1_accuracy, 4),
            "top3_recall": round(self.top3_recall, 4),
            "automated_precision": round(self.automated_precision, 4),
            "automated_coverage": round(self.automated_coverage, 4),
            "auto_decision_rate": round(self.auto_decision_rate, 4),
            "correct_auto_match": self.correct_auto_match,
            "incorrect_auto_match": self.incorrect_auto_match,
            "correct_abstention": self.correct_abstention,
            "incorrect_abstention": self.incorrect_abstention,
            "ambiguity_detection_accuracy": round(self.ambiguity_detection_accuracy, 4),
            "hard_rule_violations": self.hard_rule_violations,
            "metric_denominators": self.notes,
        }


def accumulate(metrics: MatchingMetrics, outcome: CaseOutcome) -> None:
    metrics.cases_total += 1
    if outcome.truth_id:
        metrics.cases_with_truth += 1
        if outcome.selected_id == outcome.truth_id:
            metrics.top1_correct += 1
        if outcome.truth_id in outcome.top3_ids or outcome.selected_id == outcome.truth_id:
            metrics.top3_correct += 1

    if outcome.auto_matched:
        if outcome.truth_id and outcome.selected_id == outcome.truth_id:
            metrics.correct_auto_match += 1
        else:
            metrics.incorrect_auto_match += 1
    else:
        expect_review = outcome.expect_status in {"ambiguous", "conflict", "out_of_catalog", "unmatched"} or not outcome.expect_auto
        if expect_review:
            metrics.correct_abstention += 1
        elif outcome.expect_auto and outcome.truth_id:
            metrics.incorrect_abstention += 1
        else:
            metrics.correct_abstention += 1

    if outcome.expect_status in {"ambiguous", "conflict", "out_of_catalog"}:
        metrics.status_labeled += 1
        if outcome.result_status == outcome.expect_status:
            metrics.status_match += 1


def wilson_ci(successes: int, trials: int, z: float = 1.96) -> tuple[float, float] | None:
    if trials <= 0:
        return None
    p = successes / trials
    denom = 1 + z**2 / trials
    centre = (p + z**2 / (2 * trials)) / denom
    margin = z * ((p * (1 - p) / trials + z**2 / (4 * trials**2)) ** 0.5) / denom
    return round(max(0.0, centre - margin), 4), round(min(1.0, centre + margin), 4)