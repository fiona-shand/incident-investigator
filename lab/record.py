"""Break the shop in a chosen way and save the evidence.

    python -m lab.record case-01            # uses Docker
    python -m lab.record all --local        # uses local processes and DATABASE_URL
"""

import argparse
import asyncio
import json
import shutil
import tempfile
import time
from pathlib import Path

import httpx

from lab.evidence import iso, save_case
from lab.faults import CASES, CardNet, Case, Deploy, Traffic
from lab.runners import ROOT, DockerShop, LocalShop
from lab.traffic import Customers
from shop.common import VERSIONS

try:
    from lab.heldout import CASES as HELD_OUT  # written by a person; see docs/writing-cases.md
except ModuleNotFoundError:
    HELD_OUT = {}

ALL_CASES = {**CASES, **HELD_OUT}
WARM_UP = 5


async def record(case_id: str, case: Case, local: bool, cases: Path, answers: Path) -> None:
    (ROOT / "runtime").mkdir(exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix=f"{case_id}-", dir=ROOT / "runtime"))
    shop = (LocalShop if local else DockerShop)(run_dir, case.settings)
    customers = Customers("http://127.0.0.1:8000", case.per_second, case.order_note)
    versions, deploys = dict(VERSIONS), []

    async def do(step) -> None:
        if isinstance(step, Deploy):
            deploys.append({"time": iso(time.time()), "service": step.service,
                            "from_version": versions[step.service], "to_version": step.version,
                            "summary": step.summary})
            versions[step.service] = step.version
            await asyncio.to_thread(shop.deploy, step.service, step.version, step.settings)
        elif isinstance(step, CardNet):
            async with httpx.AsyncClient() as client:
                (await client.post("http://127.0.0.1:8003/control", json={"mode": step.mode})).raise_for_status()
        elif isinstance(step, Traffic):
            customers.per_second = step.per_second

    traffic = None
    try:
        await asyncio.to_thread(shop.start)
        traffic = asyncio.create_task(customers.shop())
        await asyncio.sleep(WARM_UP)
        start = time.time()
        for at, step in case.timeline:
            await asyncio.sleep(max(0, start + at - time.time()))
            await do(step)
        await asyncio.sleep(max(0, start + case.seconds - time.time()))
        end = time.time()
    finally:
        customers.stop()
        if traffic:
            await asyncio.gather(traffic, return_exceptions=True)
        await asyncio.to_thread(shop.stop)

    folder = cases / case_id
    shutil.rmtree(folder, ignore_errors=True)
    lose = case.lose_evidence and (case.lose_evidence[0], start + case.lose_evidence[1])
    save_case(folder, run_dir, deploys, start, end, lose)
    answers.mkdir(parents=True, exist_ok=True)
    (answers / f"{case_id}.json").write_text(json.dumps(case.answer, indent=2) + "\n")
    print(f"{case_id}: {customers.sent} customer requests, saved to {folder}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("case", choices=[*ALL_CASES, "all"])
    parser.add_argument("--local", action="store_true", help="run without Docker")
    args = parser.parse_args()
    for case_id in CASES if args.case == "all" else [args.case]:
        asyncio.run(record(case_id, ALL_CASES[case_id], args.local, ROOT / "cases", ROOT / "answers"))


if __name__ == "__main__":
    main()
