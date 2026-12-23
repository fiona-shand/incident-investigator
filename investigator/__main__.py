"""Investigate one saved case:  python -m investigator case-01"""

import argparse
import asyncio
import os
import sys
from datetime import datetime
from pathlib import Path

from claude_agent_sdk import ClaudeSDKError

from investigator.agent import ROOT, Investigation, InvestigationError, investigate
from lab.hard import find_case


def load_env(path: Path) -> None:
    """Reads simple KEY=value lines. Real environment variables win."""
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        key, equals, value = line.strip().partition("=")
        if equals and value and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def show(result: Investigation, run_dir: Path) -> None:
    if report := result.report:
        where = f" in {report.service}" if report.service else ""
        print(f"\n{report.status}: {report.category}{where} ({report.confidence} confidence)\n\n{report.cause}\n")
        print("Evidence")
        for item in report.evidence:
            print(f"  [{item.ref}] {item.shows}")
        if report.ruled_out:
            print("\nRuled out")
            for item in report.ruled_out:
                print(f"  {item.cause}: {item.why}")
        print(f"\nNext step: {report.next_step}")
    for problem in result.problems:
        print(f"\nPROBLEM: {problem}")
    cost = "unknown" if result.cost_usd is None else f"${result.cost_usd:.3f} (estimate)"
    print(f"\n{result.model}: {result.tool_calls} tool calls, {result.seconds}s, cost {cost}")
    print(f"Trace: {run_dir}/trace.jsonl")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", help="a case name, such as case-01, or a path to a case folder")
    args = parser.parse_args()
    load_env(ROOT / ".env")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY is not set. Copy .env.example to .env and add your key.")
    case = Path(args.case) if Path(args.case).is_dir() else find_case(args.case)
    run_dir = ROOT / "runs" / f"{datetime.now():%Y%m%d-%H%M%S}-{case.name}"
    try:
        result = asyncio.run(investigate(case, run_dir))
    except (FileNotFoundError, InvestigationError, ClaudeSDKError) as error:
        sys.exit(f"Investigation failed: {error}")
    show(result, run_dir)
    sys.exit(1 if result.problems else 0)


if __name__ == "__main__":
    main()
