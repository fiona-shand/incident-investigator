"""Collect the saved eval tables into demo/results.json, which the results page draws.

    python -m demo.results
"""

import json
import re
from pathlib import Path

from evals.score import likely_range
from investigator.agent import ROOT
from lab.hard import CASES

RUNS = [
    ("first-score", "Small cases", "Ten short incidents, once each, Claude Sonnet 5.6"),
    ("hard-run-1", "Hard cases, first try", "Twelve long incidents, three times each, Claude Haiku 5.5"),
    ("hard-run-2", "Hard cases, test fixed", "Same incidents, after fixing two faults in the test"),
    ("hard-run-3-no-counts", "Without the error summary", "Same incidents, with a summary taken away from both"),
]


def side(cell: str) -> dict:
    right, total, why = re.match(r"(\d+) of (\d+)(?:: (.*))?$", cell.strip()).groups()
    return {"right": int(right), "of": int(total), "why": why or ""}


def read(name: str) -> dict:
    rows = [[cell.strip() for cell in line.strip("|").split("|")]
            for line in (ROOT / "evals" / "results" / f"{name}.md").read_text().splitlines()
            if re.match(r"\| (case|hard)-\d+", line)]
    cases = [{"id": case, "agent": side(agent), "prompt": side(prompt)} for case, agent, prompt in rows]
    totals = {}
    for who in ("agent", "prompt"):
        right, of = sum(case[who]["right"] for case in cases), sum(case[who]["of"] for case in cases)
        low, high = likely_range(right, of)
        totals[who] = {"right": right, "of": of, "low": round(low, 3), "high": round(high, 3)}
    return {"cases": cases, **totals}


def collect() -> dict:
    return {"runs": [{"id": name, "title": title, "about": about, **read(name)} for name, title, about in RUNS],
            "reported": {name: case.reported for name, case in CASES.items()}}


if __name__ == "__main__":
    out = Path(__file__).with_name("results.json")
    out.write_text(json.dumps(collect(), indent=1) + "\n")
    print(out, [(run["agent"]["right"], run["prompt"]["right"]) for run in collect()["runs"]])
