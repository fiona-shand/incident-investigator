"""Turn a finished eval into demo/data.json, which the demo page replays.

    python -m demo.export runs/eval-20261223-045036

It takes the first attempt at every hard case, right or wrong. Tool results are rebuilt from the case
instead of read from the trace, because a case and a question always give the same result.
"""

import json
import sys
from datetime import datetime
from pathlib import Path

from evals.score import grade
from evidence_server.store import CaseStore
from lab.hard import CASES, answer_to, find_case

ROWS = 5
CHARTS = {  # what the customer in the report would have noticed; everything else shows failing pages
    "hard-03": ("accounts", "p95_ms", "Slowest account pages, in milliseconds"),
    "hard-05": ("checkout", "p95_ms", "Slowest checkouts, in milliseconds"),
    "hard-10": ("web", "request_count", "Page views per minute"),
}


def read(trace: Path) -> tuple[list[dict], dict | None]:
    calls, report = [], None
    for line in trace.read_text().splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue  # a long line that was cut short in the public log
        if event["kind"] == "tool_call" and event["tool"].startswith("mcp__evidence__"):
            calls.append((event["tool"].removeprefix("mcp__evidence__"), event["input"]))
        elif event["kind"] == "end":
            report = event["output"]
    return calls, report


def show(store: CaseStore, tool: str, asked: dict) -> dict:
    """What the agent saw, cut down to what fits on a screen."""
    try:
        found = getattr(store, tool)(**asked)
    except (ValueError, TypeError) as error:
        return {"error": str(error)}
    if tool == "get_metrics":
        return {"points": [[ref, time[11:16], value] for ref, time, value in found["points"]]}
    if tool == "get_service_map":
        return {"services": len(found["services"])}
    rows = [{key: value for key, value in row.items() if key not in ("service", "request_id") or tool != "list_alerts"}
            for row in found["results"]]
    return {"total": found["total"], "rows": rows if tool.startswith("list_") else rows[:ROWS]}


def export(folder: Path) -> list[dict]:
    demo = []
    for name, case in CASES.items():
        store = CaseStore(find_case(name))
        start = datetime.fromisoformat(store.info["start"])

        def minute(time: str) -> float:
            return round((datetime.fromisoformat(time) - start).total_seconds() / 60, 1)
        service, metric, title = CHARTS.get(name, ("web", "failure_rate", "Pages failing"))
        calls, report = read(folder / "runs" / f"{name}-agent-1" / "trace.jsonl")
        _, prompt_report = read(folder / "runs" / f"{name}-baseline-1" / "trace.jsonl")
        answer = answer_to(name)
        demo.append({
            "id": name, "reported": case.reported, "logs": len(store.logs), "answer": answer,
            "chart": {"title": title, "metric": metric,
                      "values": [point["value"] or 0 for point in store.metrics[service][metric]]},
            "alerts": [{"at": minute(a["time"]), "ref": a["ref"], "title": a["title"]} for a in store.alerts],
            "deploys": [{"at": minute(d["time"]), "ref": d["ref"], "service": d["service"],
                         "summary": d["summary"]} for d in store.deploys],
            "steps": [{"tool": tool, "asked": asked, "saw": show(store, tool, asked)} for tool, asked in calls],
            "agent": {**report, "right": grade(report, answer)[0]},
            "prompt": prompt_report and {"cause": prompt_report["cause"], "right": grade(prompt_report, answer)[0]},
        })
    return demo


if __name__ == "__main__":
    out = Path(__file__).with_name("data.json")
    out.write_text("[\n" + ",\n".join(json.dumps(case) for case in export(Path(sys.argv[1]))) + "\n]\n")
    print(f"{out}: {out.stat().st_size / 1000:.0f} KB")
