"""The demo page must show what really happened, wrong answers included."""

import json

from demo.export import show
from demo.results import collect
from evals.score import grade
from evidence_server.store import CaseStore
from investigator.agent import ROOT
from lab.hard import CASES, answer_to, find_case

DEMO = json.loads((ROOT / "demo" / "data.json").read_text())


def test_the_demo_matches_the_cases_and_the_scorer():
    assert [case["id"] for case in DEMO] == list(CASES)
    for case in DEMO:
        assert case["answer"] == answer_to(case["id"])
        assert case["agent"]["right"] == grade(case["agent"], case["answer"])[0]
    assert sum(case["agent"]["right"] for case in DEMO) == 10


def test_the_replayed_steps_are_what_the_tools_return():
    case = DEMO[0]
    store = CaseStore(find_case(case["id"]))
    for step in case["steps"]:
        assert step["saw"] == json.loads(json.dumps(show(store, step["tool"], step["asked"])))


def test_the_results_page_matches_the_saved_tables():
    saved = json.loads((ROOT / "demo" / "results.json").read_text())
    assert saved == json.loads(json.dumps(collect()))
    assert [(run["agent"]["right"], run["prompt"]["right"]) for run in saved["runs"]] == [
        (10, 10), (27, 30), (34, 33), (32, 33)]


def test_missing_metrics_show_as_missing_on_the_map():
    heat = next(case["heat"] for case in DEMO if case["id"] == "hard-11")
    assert heat["pricing"][-1] is None and heat["web"][-1] > 0.1
