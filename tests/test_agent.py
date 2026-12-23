"""The whole pipeline with a scripted model: real SDK, real MCP server, no cost."""

import asyncio
import json

import pytest

from investigator.agent import ROOT, TOOLS, investigate
from tests.fake_claude import REPORT_TOOL, FakeClaude

CASE = ROOT / "cases" / "case-01"


@pytest.fixture
def run(monkeypatch, tmp_path):
    def go(baseline=False, counts=True, **options):
        with FakeClaude(**options) as fake:
            monkeypatch.setenv("ANTHROPIC_BASE_URL", fake.url)
            monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-key-for-tests")
            monkeypatch.setenv("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "1")
            return asyncio.run(investigate(CASE, tmp_path, baseline, counts)), fake
    return go


def test_one_case_runs_from_start_to_finish(run, tmp_path):
    result, _ = run()
    assert result.problems == []
    assert result.report.service == "payments"
    assert result.tool_calls == 3
    kinds = [json.loads(line)["kind"] for line in (tmp_path / "trace.jsonl").read_text().splitlines()]
    assert kinds[0] == "prompt" and kinds[-1] == "end"
    assert kinds.count("tool_call") == kinds.count("tool_result")
    assert json.loads((tmp_path / "result.json").read_text())["cost_usd"] is not None


def test_the_model_is_offered_only_the_evidence_tools(run):
    """No shell, file or web tools: checked against what was really sent to the API."""
    result, fake = run()
    assert set(result.available_tools) == {*TOOLS, REPORT_TOOL}
    # The SDK also sends a placeholder entry, which is not in the list of tools a run may use.
    assert fake.offered_tools - {"DeferredToolPlaceholder"} == {*TOOLS, REPORT_TOOL}


def test_the_baseline_gets_the_evidence_but_no_tools(run):
    result, fake = run(baseline=True)
    assert result.problems == [] and result.tool_calls == 0
    assert fake.offered_tools - {"DeferredToolPlaceholder"} == {REPORT_TOOL}


def test_an_invented_citation_is_caught(run):
    result, _ = run(invented_ref="log:payments:999999")
    assert result.problems == ["log:payments:999999 does not exist"]


def test_the_turn_limit_stops_a_run(run, monkeypatch):
    monkeypatch.setenv("INVESTIGATOR_MAX_TURNS", "1")
    result, _ = run()
    assert result.outcome == "error_max_turns"
    assert result.report is None and result.problems


def test_the_spending_limit_stops_a_run(run, monkeypatch):
    monkeypatch.setenv("INVESTIGATOR_MAX_USD", "0.01")
    result, _ = run(input_tokens=1_000_000)
    assert result.outcome == "error_max_budget_usd"
    assert result.report is None and result.problems


def test_the_error_summary_can_be_taken_away(run):
    _, fake = run(counts=False)
    assert "mcp__evidence__count_logs" not in fake.offered_tools
    assert "mcp__evidence__search_logs" in fake.offered_tools
