"""Scores reports against the answers with plain code. No AI judge."""

import math
from dataclasses import dataclass
from statistics import mean


@dataclass(frozen=True)
class Score:
    case: str
    mode: str  # agent or baseline
    correct: bool
    overconfident: bool  # wrong, but claimed high confidence
    bad_citations: int
    why: str  # short reason when wrong
    cost_usd: float
    seconds: float


def grade(report: dict | None, answer: dict) -> tuple[bool, str]:
    """Right means the right status and, if there is a cause, its kind and its service."""
    if report is None:
        return False, "no report"
    if report["status"] != answer["status"]:
        return False, f"said {report['status']}, expected {answer['status']}"
    if answer["status"] != "cause_found":
        return True, ""
    if report["category"] != answer["category"]:
        return False, f"said {report['category']}, expected {answer['category']}"
    if report["service"] not in answer["services"]:
        return False, f"blamed {report['service']}, expected {' or '.join(answer['services'])}"
    return True, ""


def score(case: str, mode: str, result: dict, answer: dict) -> Score:
    report = result["report"]
    correct, why = grade(report, answer)
    return Score(
        case=case, mode=mode, correct=correct, why=why,
        overconfident=bool(report) and not correct and report["confidence"] == "high",
        bad_citations=sum("does not exist" in problem or "never read" in problem for problem in result["problems"]),
        cost_usd=result["cost_usd"] or 0, seconds=result["seconds"])


def likely_range(right: int, total: int) -> tuple[float, float]:
    """95% Wilson interval: how much a score this small could move by luck.

    Repeats of one case are not independent, so with repeats the true range is wider.
    """
    if total == 0:
        return 0, 1
    z, share = 1.96, right / total
    middle = (share + z * z / (2 * total)) / (1 + z * z / total)
    spread = z * math.sqrt(share * (1 - share) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return max(0, middle - spread), min(1, middle + spread)


def summary(scores: list[Score]) -> dict:
    right, total = sum(s.correct for s in scores), len(scores)
    by_case: dict[str, list[bool]] = {}
    for s in scores:
        by_case.setdefault(s.case, []).append(s.correct)
    low, high = likely_range(right, total)
    return {
        "runs": total, "correct": right, "accuracy": right / total, "range_low": low, "range_high": high,
        "always_right": sum(all(results) for results in by_case.values()), "cases": len(by_case),
        "overconfident": sum(s.overconfident for s in scores),
        "runs_with_bad_citations": sum(s.bad_citations > 0 for s in scores),
        "mean_cost_usd": mean(s.cost_usd for s in scores), "mean_seconds": mean(s.seconds for s in scores),
        "total_cost_usd": sum(s.cost_usd for s in scores),
    }
