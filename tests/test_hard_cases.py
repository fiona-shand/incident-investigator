"""The hard cases must be fair: healthy at first, solvable from the evidence, and full of distractions."""

import json

import pytest

from evidence_server.store import CaseStore
from investigator.agent import REF
from investigator.baseline import everything_at_once
from investigator.report import Category
from lab.hard import CASES, answer_to, find_case
from lab.simulate import START, HardCase, Shop, generate

# What a person would need to find: (service, words in a log line or None, metric or None)
KEY_EVIDENCE = {
    "hard-01": ("tax", "'region_code' is required"), "hard-02": ("orders", "PoolTimeout"),
    "hard-03": ("orders", "orders_by_customer"), "hard-04": ("shipping", "parcelnet refused"),
    "hard-05": ("payments", "no answer from cardnet"), "hard-06": ("accounts", "service started"),
    "hard-07": ("inventory", "PoolTimeout"), "hard-08": ("orders", "No space left"),
    "hard-09": ("shipping", "'weight_grams' is required"), "hard-12": ("inventory", "PoolTimeout"),
}


@pytest.fixture(scope="module", params=CASES)
def case(request):
    return request.param, CaseStore(find_case(request.param))


def mean(store, service, metric, start, end):
    values = [point["value"] or 0 for point in store.metrics[service][metric][start:end]]
    return sum(values) / len(values)


def test_it_is_healthy_at_first_and_busy(case):
    name, store = case
    assert mean(store, "web", "failure_rate", 0, 15) < 0.01
    assert len(store.logs) > 25_000 and len(store.deploys) >= 12


def test_the_answer_is_valid_and_not_given_away(case):
    name, store = case
    answer = answer_to(name)
    text = "".join(path.read_text() for path in store.folder.rglob("*.json*"))
    assert answer["category"] in set(Category) and answer["explanation"] not in text
    assert answer["status"] != "cause_found" or set(answer["services"]) <= set(store.services)
    assert answer["category"] == "none" or answer["category"] not in text


def test_the_evidence_is_there_and_starts_after_the_cause(case):
    name, store = case
    if name not in KEY_EVIDENCE:
        pytest.skip("no cause to find")
    service, words = KEY_EVIDENCE[name]
    found = [line for line in store.logs if line["service"] == service and words in json.dumps(line)]
    changes = [d["time"] for d, planned in zip(store.deploys, Shop(name, CASES[name]).planned) if planned.settings]
    since = min(changes, default=START.isoformat())
    assert len([line for line in found if line["time"] > since]) >= 2


def test_the_baseline_sees_a_sensible_amount(case):
    """Enough to be a fair rival, small enough to be one affordable prompt, and every ref in it is real."""
    name, store = case
    prompt = everything_at_once(store)
    assert 30_000 < len(prompt) < 80_000
    assert set(REF.findall(prompt)) <= store.refs()
    if name in KEY_EVIDENCE and name != "hard-06":
        assert KEY_EVIDENCE[name][1] in prompt


def test_the_peak_alone_breaks_nothing():
    store = CaseStore(find_case("hard-10"))
    assert mean(store, "web", "failure_rate", 0, 120) < 0.01
    assert all(planned.settings == {} for planned in Shop("hard-10", CASES["hard-10"]).planned)


def test_a_case_always_comes_out_the_same(tmp_path):
    small = HardCase("x", {"status": "no_fault"})
    generate("same", small, tmp_path / "a")
    generate("same", small, tmp_path / "b")
    for path in (tmp_path / "a").rglob("*.json*"):
        assert path.read_text() == (tmp_path / "b" / path.relative_to(tmp_path / "a")).read_text()


def test_without_counts_the_baseline_still_gets_errors_but_no_summary(case):
    _, store = case
    prompt = everything_at_once(store, counts=False)
    assert "over_time" not in prompt and '"level": "error"' in prompt
    assert set(REF.findall(prompt)) <= store.refs()
