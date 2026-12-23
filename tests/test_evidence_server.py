import asyncio
import json
import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from evidence_server.store import BadRequest, CaseStore
from investigator.agent import ROOT

CASE = ROOT / "cases" / "case-01"


@pytest.fixture(scope="module")
def store():
    return CaseStore(CASE)


def test_alerts_and_deploys_have_refs(store):
    assert [a["ref"] for a in store.list_alerts()["results"]] == ["alert:1"]
    assert [d["ref"] for d in store.list_deploys()["results"]] == ["deploy:1", "deploy:2"]


def test_the_service_map_shows_who_calls_whom(store):
    services = store.get_service_map()["services"]
    assert services["web"]["calls"] == ["stock", "payments"]
    assert "memory_mb" in services["stock"]["metrics"] and services["cardnet"]["metrics"] == []


def test_log_filters_combine(store):
    found = store.search_logs(service="payments", level="warning", contains="AMOUNT_MINOR", limit=5)
    assert found["returned"] == 5
    assert all(line["service"] == "payments" and line["level"] == "warning" for line in found["results"])


def test_one_request_can_be_followed_across_services(store):
    request_id = store.search_logs(service="payments", level="warning", limit=1)["results"][0]["request_id"]
    lines = store.search_logs(request_id=request_id)["results"]
    assert {line["service"] for line in lines} == {"web", "stock", "payments"}


def test_long_results_say_they_were_cut(store):
    found = store.search_logs(limit=10)
    assert found["truncated"] and found["total"] > 10 and "Narrow the filters" in found["note"]


def test_counting_shows_when_a_problem_began(store):
    rejected = store.count_logs(service="payments", level="warning")["results"]
    assert len(rejected) == 1 and rejected[0]["count"] == rejected[0]["over_time"][0] + sum(
        rejected[0]["over_time"][1:])
    everything = store.count_logs()["results"]
    started = next(group for group in everything if group["message"] == "charge accepted")
    assert started["over_time"][0] > 0 and started["over_time"][-1] == 0


def test_long_metrics_are_shortened_but_keep_their_peak():
    from lab.hard import find_case
    hard = CaseStore(find_case("hard-01"))
    shown = hard.get_metrics("web", "failure_rate")
    peak = max(point["value"] for point in hard.metrics["web"]["failure_rate"])
    assert len(shown["points"]) <= 24 and "highest of every" in shown["note"]
    assert max(float(point.split()[2]) for point in shown["points"]) == peak
    assert {point.split()[0] for point in shown["points"]} <= hard.refs()


def test_no_matches_is_an_empty_result(store):
    found = store.search_logs(contains="text that is not there")
    assert found == {"returned": 0, "total": 0, "truncated": False, "results": []}


def test_time_window(store):
    deploy = store.list_deploys()["results"][1]["time"]
    def values(**window):
        points = store.get_metrics("payments", "rejection_rate", **window)["points"]
        return [float(point.split()[2]) for point in points]
    assert max(values(end=deploy)[:-1]) < 0.2
    assert min(values(start=deploy)[1:]) == 1


@pytest.mark.parametrize("arguments, message", [
    ({"service": "billing"}, "unknown service"),
    ({"level": "fatal"}, "unknown level"),
    ({"limit": 0}, "limit must be"),
    ({"limit": 101}, "limit must be"),
    ({"start": "yesterday"}, "start must be a full time"),
    ({"start": "2026-01-01T10:00:00"}, "with a zone"),
    ({"start": "2026-01-02T00:00:00+00:00", "end": "2026-01-01T00:00:00+00:00"}, "before end"),
])
def test_bad_log_searches_explain_themselves(store, arguments, message):
    with pytest.raises(BadRequest, match=message):
        store.search_logs(**arguments)


def test_bad_metrics_explain_themselves(store):
    with pytest.raises(BadRequest, match="has no metric 'cpu'"):
        store.get_metrics("web", "cpu")
    with pytest.raises(BadRequest, match="no metrics"):
        store.get_metrics("database", "p95_ms")


def test_any_mcp_client_can_use_the_server():
    """Uses the plain MCP client, not the agent."""
    async def go():
        server = StdioServerParameters(command=sys.executable, args=["-m", "evidence_server", str(CASE)],
                                       cwd=ROOT)
        async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            good = await session.call_tool("list_deploys", {})
            bad = await session.call_tool("search_logs", {"service": "billing"})
            return tools, good, bad

    tools, good, bad = asyncio.run(go())
    assert {t.name for t in tools} == {"list_alerts", "list_deploys", "get_service_map",
                                       "count_logs", "search_logs", "get_metrics"}
    assert all(t.annotations.read_only_hint for t in tools)
    assert json.loads(good.content[0].text)["total"] == 2
    assert bad.is_error and "Use one of: web, payments, stock, database, cardnet" in bad.content[0].text
