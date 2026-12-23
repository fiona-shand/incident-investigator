"""Run the eval and write a results table.

    python -m evals                          # ten tuning cases, agent and baseline, once each
    python -m evals --set heldout --repeats 3 --save final
    python -m evals --set hard --model claude-haiku-5-5
    python -m evals --cases case-03 --mode agent
"""

import argparse
import asyncio
import json
import os
import subprocess
import sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from claude_agent_sdk import ClaudeSDKError

from evals.score import Score, score, summary
from investigator.__main__ import load_env
from investigator.agent import ROOT, InvestigationError, investigate
from lab.faults import CASES as TUNING
from lab.hard import CASES as HARD
from lab.hard import answer_to, find_case

LABELS = {"agent": "Agent with tools", "baseline": "Baseline: one prompt, no tools"}


def table(rows: list[list], header: list[str]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(str(cell) for cell in line) + " |" for line in lines)


def write_report(scores: list[Score], about: dict) -> str:
    modes = [mode for mode in LABELS if any(s.mode == mode for s in scores)]
    overall, results = [], {mode: summary([s for s in scores if s.mode == mode]) for mode in modes}
    for mode, r in results.items():
        overall.append([LABELS[mode], f"**{r['correct']} of {r['runs']}** ({r['accuracy']:.0%})",
                        f"{r['range_low']:.0%} to {r['range_high']:.0%}", f"{r['always_right']} of {r['cases']}",
                        r["overconfident"], r["runs_with_bad_citations"], f"${r['mean_cost_usd']:.3f}",
                        f"{r['mean_seconds']:.0f} s"])
    per_case = []
    for case in sorted({s.case for s in scores}):
        row = [case]
        for mode in modes:
            runs = [s for s in scores if s.case == case and s.mode == mode]
            misses = sorted({s.why for s in runs if s.why})
            row.append(f"{sum(s.correct for s in runs)} of {len(runs)}" + (f": {'; '.join(misses)}" if misses else ""))
        per_case.append(row)
    return "\n\n".join([
        "# Eval results",
        f"{about['date']} · {about['set']} · model `{about['model']}` · commit `{about['commit']}` · "
        f"total cost ${sum(s.cost_usd for s in scores):.2f} (SDK estimate)"
        + (f"\n\n**Partial result.** The eval stopped early because {about['stopped']}" if about["stopped"] else ""),
        table(overall, ["", "Correct", "Likely range", "Cases always right", "Wrong but highly confident",
                        "Runs with bad citations", "Cost per run", "Time per run"]),
        "The likely range is a 95% interval. With this few cases, small differences can be luck.",
        "## By case", table(per_case, ["Case", *[LABELS[mode] for mode in modes]])]) + "\n"


def set_of(case: str) -> str:
    return "tuning" if case in TUNING else "hard" if case in HARD else "heldout"


def commit() -> str:
    def git(*args):
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    changed = " with local changes" if git("status", "--porcelain") else ""
    return (git("rev-parse", "--short", "HEAD") or "none") + changed


async def run(cases: list[str], modes: list[str], repeats: int, max_usd: float, out: Path,
              at_once: int, counts: bool = True) -> tuple[list[Score], str]:
    """Returns the scores, and why it stopped early if it did."""
    jobs = [(case, find_case(case), mode, attempt)
            for case in cases for mode in modes for attempt in range(1, repeats + 1)]
    waiting = iter(jobs)
    done: dict[tuple, Score] = {}
    stopped = ""

    async def worker() -> None:
        nonlocal stopped
        for case, folder, mode, attempt in waiting:  # workers share one list, so each job runs once
            if stopped:
                return
            if sum(s.cost_usd for s in done.values()) >= max_usd:
                stopped = "it reached the spending limit"
                return
            try:
                result = await investigate(folder, out / "runs" / f"{case}-{mode}-{attempt}",
                                           baseline=mode == "baseline", counts=counts)
            except (InvestigationError, ClaudeSDKError) as error:
                stopped = f"Claude could not be reached: {error}"
                return
            record = {**asdict(result), "report": result.report.model_dump(mode="json") if result.report else None}
            scored = done[case, mode, attempt] = score(case, mode, record, answer_to(case))
            print(f"{case} {mode:<8} {'right' if scored.correct else 'WRONG: ' + scored.why}  "
                  f"(${scored.cost_usd:.3f}, {scored.seconds:.0f}s, {len(done)} of {len(jobs)} done)", flush=True)
            if result.problems:
                print(f"  {'; '.join(result.problems)}", flush=True)

    await asyncio.gather(*(worker() for _ in range(at_once)))
    order = [(case, mode, attempt) for case, _, mode, attempt in jobs]
    return [done[key] for key in order if key in done], stopped


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--set", choices=["tuning", "hard", "heldout"], default="tuning")
    parser.add_argument("--cases", nargs="+", help="run only these cases")
    parser.add_argument("--mode", choices=["agent", "baseline", "both"], default="both")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--max-usd", type=float, default=5, help="stop starting new runs after this much")
    parser.add_argument("--no-counts", action="store_true", help="take the error summary away from both sides")
    parser.add_argument("--at-once", type=int, default=4, help="runs to do at the same time")
    parser.add_argument("--model", help="use this model for the agent and the baseline")
    parser.add_argument("--save", metavar="NAME", help="keep the table in evals/results/NAME.md, to commit")
    args = parser.parse_args()
    load_env(ROOT / ".env")
    if args.model:
        os.environ["INVESTIGATOR_MODEL"] = args.model
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY is not set. Copy .env.example to .env and add your key.")

    saved = [*sorted(path.name for path in (ROOT / "cases").glob("case-*")), *HARD]
    cases = args.cases or [case for case in saved if set_of(case) == args.set]
    if missing := [case for case in cases if case not in saved]:
        sys.exit(f"not recorded yet: {', '.join(missing)}")
    if not cases:
        sys.exit("There are no held-back cases yet. See docs/writing-cases.md.")
    modes = ["agent", "baseline"] if args.mode == "both" else [args.mode]
    out = ROOT / "runs" / f"eval-{datetime.now():%Y%m%d-%H%M%S}"
    about = {"date": f"{datetime.now():%Y-%m-%d}", "commit": commit(),
             "set": ("chosen cases" if args.cases else f"{args.set} cases")
                    + (", no error counts" if args.no_counts else ""),
             "model": os.environ.get("INVESTIGATOR_MODEL", "claude-sonnet-5-6")}
    print(f"{len(cases) * len(modes) * args.repeats} runs, stopping at about ${args.max_usd:.2f}")
    scores, about["stopped"] = asyncio.run(
        run(cases, modes, args.repeats, args.max_usd, out, args.at_once, counts=not args.no_counts))
    if not scores:
        sys.exit(f"No scores: {about['stopped']}")

    report = write_report(scores, about)
    (out / "results.md").write_text(report)
    (out / "results.json").write_text(json.dumps({**about, "scores": [asdict(s) for s in scores]}, indent=2) + "\n")
    if args.save:
        kept = ROOT / "evals" / "results"
        kept.mkdir(exist_ok=True)
        for name in ("results.md", "results.json"):
            (kept / f"{args.save}{Path(name).suffix}").write_text((out / name).read_text())
    print(f"\n{report}\nEvery run is in {out}")
    if about["stopped"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
