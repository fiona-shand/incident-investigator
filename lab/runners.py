"""Two ways to run the shop: Docker (the normal way) or plain local processes."""

import os
import subprocess
import sys
import time
from pathlib import Path

import httpx

from shop.__main__ import PORTS

ROOT = Path(__file__).resolve().parent.parent
VERSIONS = {"web": "3.1.0", "payments": "1.4.1", "stock": "2.3.0"}


def wait_until_ready(service: str, version: str, timeout: float = 60) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if httpx.get(f"http://127.0.0.1:{PORTS[service]}/health", timeout=1).json()["version"] == version:
                return
        except (httpx.HTTPError, ValueError, KeyError):
            pass
        time.sleep(0.2)
    raise TimeoutError(f"{service} {version} did not start within {timeout:.0f}s")


class DockerShop:
    def __init__(self, log_dir: Path):
        self.versions = dict(VERSIONS)
        self.log_dir = log_dir

    def _compose(self, *args: str) -> None:
        env = {**os.environ, "SHOP_LOG_DIR": str(self.log_dir),
               **{f"{name.upper()}_VERSION": version for name, version in self.versions.items()}}
        subprocess.run(["docker", "compose", *args], cwd=ROOT, env=env, check=True)

    def start(self) -> None:
        self._compose("up", "-d", "--build", "--force-recreate")
        for service, version in self.versions.items():
            wait_until_ready(service, version)

    def deploy(self, service: str, version: str) -> None:
        self.versions[service] = version
        self._compose("up", "-d", "--no-deps", service)
        wait_until_ready(service, version)

    def stop(self) -> None:
        self._compose("down", "-v")


class LocalShop:
    """Needs a Postgres you already run; set DATABASE_URL to an empty database."""

    def __init__(self, log_dir: Path):
        self.log_dir = log_dir
        self.processes: dict[str, subprocess.Popen] = {}

    def _launch(self, service: str, version: str) -> None:
        env = {**os.environ, "LOG_DIR": str(self.log_dir), "SERVICE_VERSION": version}
        self.processes[service] = subprocess.Popen([sys.executable, "-m", "shop", service], cwd=ROOT, env=env)
        wait_until_ready(service, version)

    def _halt(self, service: str) -> None:
        process = self.processes.pop(service)
        process.terminate()
        process.wait(timeout=15)

    def start(self) -> None:
        for service in ("payments", "stock", "web"):
            self._launch(service, VERSIONS[service])

    def deploy(self, service: str, version: str) -> None:
        self._halt(service)
        self._launch(service, version)

    def stop(self) -> None:
        for service in list(self.processes):
            self._halt(service)
