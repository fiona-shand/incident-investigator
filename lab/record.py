"""Break the shop in a chosen way and save the evidence.

    python -m lab.record case-01            # uses Docker
    python -m lab.record case-01 --local    # uses local processes and DATABASE_URL
"""

import argparse
import asyncio
import json
import shutil
import tempfile
import time
from pathlib import Path

from lab.evidence import iso, read_logs, save_case
from lab.faults import FAULTS, Deploy
from lab.runners import ROOT, DockerShop, LocalShop
from lab.traffic import send_traffic

WARM_UP = 5


async def record(case_id: str, local: bool, phase: int, cases: Path, answers: Path) -> Path:
    fault = FAULTS[case_id]
    runtime = ROOT / "runtime"
    runtime.mkdir(exist_ok=True)
    log_dir = Path(tempfile.mkdtemp(prefix=f"{case_id}-", dir=runtime))
    shop = LocalShop(log_dir) if local else DockerShop(log_dir)
    deploys: list[dict] = []

    async def deploy(change: Deploy) -> None:
        print(f"  deploying {change.service} {change.new}")
        deploys.append({"time": iso(time.time()), "service": change.service, "from_version": change.old,
                        "to_version": change.new, "summary": change.summary})
        await asyncio.to_thread(shop.deploy, change.service, change.new)

    stop = asyncio.Event()
    traffic = None
    try:
        print(f"{case_id}: starting the shop")
        await asyncio.to_thread(shop.start)
        traffic = asyncio.create_task(send_traffic("http://127.0.0.1:8000", stop))
        await asyncio.sleep(WARM_UP)
        start = time.time()
        await asyncio.sleep(phase / 2)
        await deploy(fault.harmless)
        await asyncio.sleep(phase / 2)
        await deploy(fault.breaking)
        await asyncio.sleep(phase)
        end = time.time()
        stop.set()
        print(f"  sent {await traffic} requests")
    finally:
        stop.set()
        if traffic:
            await asyncio.gather(traffic, return_exceptions=True)
        await asyncio.to_thread(shop.stop)

    folder = cases / case_id
    shutil.rmtree(folder, ignore_errors=True)
    save_case(folder, read_logs(log_dir, start, end), deploys, start, end)
    answers.mkdir(parents=True, exist_ok=True)
    (answers / f"{case_id}.json").write_text(json.dumps(fault.answer, indent=2) + "\n")
    print(f"  saved {folder}")
    return folder


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("case", choices=sorted(FAULTS))
    parser.add_argument("--local", action="store_true", help="run without Docker")
    parser.add_argument("--phase", type=int, default=60, help="seconds of healthy, then broken, traffic")
    args = parser.parse_args()
    asyncio.run(record(args.case, args.local, args.phase, ROOT / "cases", ROOT / "answers"))


if __name__ == "__main__":
    main()
