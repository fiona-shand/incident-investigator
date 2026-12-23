import json
import subprocess
import sys

import pytest

from evals.__main__ import write_report
from evals.score import grade, likely_range, score, summary
from investigator.agent import ROOT
from investigator.report import Evidence, Report, citation_problems
from tests.fake_claude import FakeClaude

ANSWER = {"status": "cause_found", "category": "disk_full", "services": ["payments"], "explanation": "x"}


def report(**changes):
    return {"status": "cause_found", "category": "disk_full", "service": "payments", "confidence": "high", **changes}


def result(**changes):
    return {"report": report(), "problems": [], "cost_usd": 0.1, "seconds": 10, **changes}


@pytest.mark.parametrize("changes, right, reason", [
    ({}, True, ""),
    ({"category": "bad_deploy"}, False, "said bad_deploy"),
    ({"service": "web"}, False, "blamed web"),
    ({"status": "not_enough_evidence", "category": "none"}, False, "said not_enough_evidence"),
])
def test_a_cause_needs_the_right_kind_and_service(changes, right, reason):
    correct, why = grade(report(**changes), ANSWER)
    assert correct is right and why.startswith(reason)


def test_inventing_a_cause_when_nothing_is_wrong_is_a_miss():
    healthy = {"status": "no_fault", "category": "none", "services": []}
    assert grade(report(), healthy)[0] is False
    assert grade(report(status="no_fault", category="none", service=None), healthy)[0] is True


def test_no_report_is_a_miss():
    assert grade(None, ANSWER) == (False, "no report")


def test_only_wrong_answers_count_as_overconfident():
    assert not score("c", "agent", result(), ANSWER).overconfident
    assert score("c", "agent", result(report=report(service="web")), ANSWER).overconfident
    assert not score("c", "agent", result(report=report(service="web", confidence="low")), ANSWER).overconfident


def test_summary_counts_cases_that_are_right_every_time():
    right, wrong = result(), result(report=report(service="web"), problems=["log:web:9 does not exist"])
    scores = [score("a", "agent", right, ANSWER), score("a", "agent", right, ANSWER),
              score("b", "agent", right, ANSWER), score("b", "agent", wrong, ANSWER)]
    totals = summary(scores)
    assert (totals["correct"], totals["runs"]) == (3, 4)
    assert (totals["always_right"], totals["cases"]) == (1, 2)
    assert totals["runs_with_bad_citations"] == 1
    about = {"date": "d", "set": "s", "model": "m", "commit": "c", "stopped": "it broke"}
    assert "Partial result" in write_report(scores, about) and "3 of 4" in write_report(scores, about)


def test_a_small_perfect_score_still_has_a_wide_range():
    low, high = likely_range(10, 10)
    assert 0.70 < low < 0.75 and high == pytest.approx(1)


def cited(*refs):
    return Report(**report(), cause="x", ruled_out=[], next_step="x",
                  evidence=[Evidence(ref=ref, shows="x") for ref in refs])


def test_citations_must_exist_and_have_been_read():
    exists, read = {"log:web:1", "log:web:2"}, {"log:web:1"}
    assert citation_problems(cited("log:web:1"), exists, read) == []
    assert citation_problems(cited("log:web:2"), exists, read) == ["log:web:2 was never read by the agent"]
    assert citation_problems(cited("log:web:9"), exists, read) == ["log:web:9 does not exist"]
    assert citation_problems(cited(), exists, read) == ["names a cause but cites no evidence"]


def test_the_eval_command_runs_and_can_mark_answers_wrong(monkeypatch):
    """The stand-in always blames a payments deploy: right for case-01, wrong for case-09."""
    with FakeClaude() as fake:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", fake.url)
        monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-key-for-tests")
        done = subprocess.run([sys.executable, "-m", "evals", "--cases", "case-01", "case-09"], cwd=ROOT,
                              capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr
    assert "4 runs" in done.stdout
    out = done.stdout.strip().rsplit("Every run is in ", 1)[1]
    scores = json.loads(open(f"{out}/results.json").read())["scores"]
    assert {(s["case"], s["mode"]): s["correct"] for s in scores} == {
        ("case-01", "agent"): True, ("case-01", "baseline"): True,
        ("case-09", "agent"): False, ("case-09", "baseline"): False}


def test_an_account_problem_is_never_scored_as_a_wrong_answer(monkeypatch):
    with FakeClaude(no_credit=True) as fake:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", fake.url)
        monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-key-for-tests")
        done = subprocess.run([sys.executable, "-m", "evals", "--cases", "case-01"], cwd=ROOT,
                              capture_output=True, text=True, timeout=120)
    assert done.returncode == 1
    assert "WRONG" not in done.stdout and "redit balance is too low" in done.stderr
