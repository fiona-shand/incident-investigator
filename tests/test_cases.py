"""Checks on the saved cases themselves, and on how evidence is built."""

import json

import pytest

from evidence_server.store import CaseStore
from investigator.agent import ROOT
from investigator.report import Category, Evidence, Report, citation_problems
from lab.evidence import build_alerts, build_metrics, iso

CASES = sorted((ROOT / "cases").glob("case-*"))


@pytest.mark.parametrize("case", CASES, ids=lambda path: path.name)
def test_the_answer_is_not_in_the_case_folder(case):
    answer = json.loads((ROOT / "answers" / f"{case.name}.json").read_text())
    evidence = "".join(path.read_text() for path in case.rglob("*") if path.is_file())
    assert answer["category"] in set(Category)
    assert answer["category"] not in evidence
    assert answer["explanation"] not in evidence


def test_case_01_points_away_from_the_cause():
    """Web raises the only alert, while payments never returns a 5xx."""
    store = CaseStore(ROOT / "cases" / "case-01")
    assert [alert["service"] for alert in store.alerts] == ["web"]
    assert max(p["value"] for p in store.metrics["payments"]["failure_rate"]) == 0


def request(at, status):
    return {"time": iso(at), "message": "request finished", "status": status, "duration_ms": 10}


def test_metrics_keep_failures_and_rejections_apart():
    logs = {"web": [request(101, 200), request(102, 502), request(103, 402), request(104, 200)]}
    web = build_metrics(logs, 100, 105)["web"]
    assert web["failure_rate"][0]["value"] == web["rejection_rate"][0]["value"] == 0.25


def test_an_alert_needs_two_bad_periods_in_a_row():
    blip = {"web": [request(101, 502), request(106, 200), request(111, 502)]}
    lasting = {"web": [request(101, 200), request(106, 502), request(111, 502)]}
    assert build_alerts(build_metrics(blip, 100, 115)) == []
    assert len(build_alerts(build_metrics(lasting, 100, 115))) == 1


def report(*refs):
    return Report(status="cause_found", category="bad_deploy", service="web", cause="x", confidence="low",
                  evidence=[Evidence(ref=ref, shows="x") for ref in refs], ruled_out=[], next_step="x")


def test_citations_must_exist_and_have_been_read():
    exists, read = {"log:web:1", "log:web:2"}, {"log:web:1"}
    assert citation_problems(report("log:web:1"), exists, read) == []
    assert citation_problems(report("log:web:2"), exists, read) == ["log:web:2 was never read by the agent"]
    assert citation_problems(report("log:web:9"), exists, read) == ["log:web:9 does not exist"]
    assert citation_problems(report(), exists, read) == ["names a cause but cites no evidence"]
