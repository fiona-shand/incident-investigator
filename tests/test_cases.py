"""Checks on the saved cases: is the evidence really there, and is the answer really not?"""

import json

import pytest

from evidence_server.store import CaseStore
from investigator.agent import ROOT
from investigator.report import Category
from lab.evidence import build_alerts, build_metrics, iso
from lab.faults import CASES as TUNING

SAVED = sorted((ROOT / "cases").glob("case-*"))


def load(name: str) -> CaseStore:
    return CaseStore(ROOT / "cases" / name)


def values(store, service, metric):
    return [point["value"] or 0 for point in store.metrics[service][metric]]


def alerted(store):
    return {alert["title"].split(": ")[1] for alert in store.alerts}


def messages(store, service):
    return {line["message"] for line in store.logs if line["service"] == service and line["level"] != "info"}


def test_every_tuning_case_is_saved():
    assert {path.name for path in SAVED} >= set(TUNING)


@pytest.mark.parametrize("case", SAVED, ids=lambda path: path.name)
def test_the_answer_is_valid_and_not_in_the_case_folder(case):
    answer = json.loads((ROOT / "answers" / f"{case.name}.json").read_text())
    evidence = "".join(path.read_text() for path in case.rglob("*") if path.is_file())
    assert answer["category"] in set(Category)
    assert answer["explanation"] not in evidence
    if answer["status"] == "cause_found":
        assert answer["category"] not in evidence
        assert answer["services"] and set(answer["services"]) <= set(load(case.name).services)


@pytest.mark.parametrize("case", SAVED, ids=lambda path: path.name)
def test_the_shop_is_healthy_at_first(case):
    """A case that starts out broken has two problems in it, and only one answer."""
    store = CaseStore(case)
    assert values(store, "web", "failure_rate")[0] == 0
    assert max(values(store, "web", "p95_ms")[:2]) < 400


def test_01_payments_breaks_checkout_without_failing_itself():
    store = load("case-01")
    assert [alert["service"] for alert in store.alerts] == ["web"]
    assert max(values(store, "payments", "failure_rate")) == 0
    assert values(store, "payments", "rejection_rate")[-1] == 1


def test_02_connections_run_out_only_when_traffic_grows():
    store = load("case-02")
    assert values(store, "stock", "db_connections_limit")[0] == 10
    assert values(store, "stock", "db_connections_limit")[-1] == 1
    assert max(values(store, "stock", "failure_rate")[:6]) == 0
    assert values(store, "stock", "failure_rate")[-1] > 0.1


def test_03_only_order_history_is_slow():
    store = load("case-03")
    deploy = store.deploys[1]["time"]
    slow = {line["query"] for line in store.logs if line["message"] == "slow query" and line["time"] > deploy}
    assert slow == {"order_history"}
    assert "pages are much slower than usual" in alerted(store)


def test_04_and_05_differ_in_how_cardnet_fails():
    refused, slow = load("case-04"), load("case-05")
    assert {line.get("cardnet_status") for line in refused.logs if line["level"] == "error"} >= {401}
    assert "no answer from cardnet" in messages(slow, "payments")
    assert values(refused, "payments", "p95_ms")[-1] < 100 < values(slow, "payments", "p95_ms")[-1]


def test_06_memory_climbs_resets_and_climbs_again():
    memory = values(load("case-06"), "stock", "memory_mb")
    drops = [before - after for before, after in zip(memory, memory[1:]) if before - after > 80]
    assert len(drops) >= 2 and "restarted without a deploy" in alerted(load("case-06"))


def test_07_stock_traffic_jumps_while_customers_stay_flat():
    store = load("case-07")
    web, stock = values(store, "web", "request_count"), values(store, "stock", "request_count")
    assert max(web) < 1.5 * min(web) and stock[-1] > 5 * stock[0]


def test_08_the_disk_fills_with_debug_logs():
    store = load("case-08")
    assert values(store, "payments", "disk_used_pct")[-1] == 100
    assert values(store, "payments", "debug_log_mb")[-1] > 35
    assert "could not save receipt" in messages(store, "payments")


def test_09_is_busy_but_healthy():
    store = load("case-09")
    assert alerted(store) == {"traffic is well above usual"}
    assert max(values(store, "web", "failure_rate")[-8:]) == 0


def test_10_has_a_gap_where_the_answer_would_be():
    store = load("case-10")
    last_payments_line = max(line["time"] for line in store.logs if line["service"] == "payments")
    first_failure = min(line["time"] for line in store.logs if line["message"] == "checkout failed: payment error")
    assert last_payments_line < first_failure
    assert len(values(store, "payments", "p95_ms")) < len(values(store, "web", "p95_ms"))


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
