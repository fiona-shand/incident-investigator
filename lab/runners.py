"""Two ways to run the shop: Docker (the normal way) or plain local processes."""

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import psycopg

from shop.__main__ import PORTS
from shop.common import VERSIONS

ROOT = Path(__file__).resolve().parent.parent
ORDER = ("cardnet", "payments", "stock", "web")


class Shop:
    def __init__(self, run_dir: Path, settings: dict[str, dict]):
        self.run_dir = run_dir
        self.settings = {name: {"SERVICE_VERSION": VERSIONS[name],
                                **{key: str(value) for key, value in settings.get(name, {}).items()}}
                         for name in ORDER}

    def deploy(self, service: str, version: str, settings: dict) -> None:
        self.settings[service].update({"SERVICE_VERSION": version,
                                       **{key: str(value) for key, value in settings.items()}})
        self._restart(service)
        self._wait_until_ready(service)

    def _wait_until_ready(self, service: str, timeout: float = 90) -> None:
        version = self.settings[service]["SERVICE_VERSION"]
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                health = httpx.get(f"http://127.0.0.1:{PORTS[service]}/health", timeout=1).json()
                if health["version"] == version:
                    return
            except (httpx.HTTPError, ValueError, KeyError):
                pass
            time.sleep(0.1)
        raise TimeoutError(f"{service} {version} did not start within {timeout:.0f}s")


class DockerShop(Shop):
    def _write_settings(self, service: str) -> None:
        lines = [f"{key}={value}\n" for key, value in self.settings[service].items()]
        (self.run_dir / f"{service}.env").write_text("".join(lines))

    def _compose(self, *args: str) -> None:
        subprocess.run(["docker", "compose", *args], cwd=ROOT, check=True,
                       env={**os.environ, "SHOP_RUN_DIR": str(self.run_dir)})

    def start(self) -> None:
        for service in ORDER:
            self._write_settings(service)
        self._compose("down", "-v")
        self._compose("up", "-d", "--build")
        for service in ORDER:
            self._wait_until_ready(service)

    def _restart(self, service: str) -> None:
        self._write_settings(service)
        self._compose("up", "-d", "--no-deps", service)

    def stop(self) -> None:
        self._compose("down", "-v")


class LocalShop(Shop):
    """Linux only. Needs a Postgres you already run: set DATABASE_URL to a database it may change."""

    def __init__(self, run_dir: Path, settings: dict[str, dict]):
        super().__init__(run_dir, settings)
        self.processes: dict[str, subprocess.Popen] = {}
        self._lock = threading.Lock()
        self._running = False

    def _launch(self, service: str) -> None:
        env = {**os.environ, "LOG_DIR": str(self.run_dir), "DATA_DIR": str(self.run_dir / "data"),
               **self.settings[service]}
        self.processes[service] = subprocess.Popen([sys.executable, "-m", "shop", service], cwd=ROOT, env=env)

    def _restart_crashed(self) -> None:
        """What Docker's restart policy does."""
        while self._running:
            with self._lock:
                for service, process in self.processes.items():
                    if process.poll() is not None:
                        self._launch(service)
            time.sleep(0.2)

    def _halt(self, service: str) -> None:
        self.processes[service].terminate()
        try:
            self.processes[service].wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.processes[service].kill()
            self.processes[service].wait()

    def start(self) -> None:
        with psycopg.connect(os.environ["DATABASE_URL"]) as db:
            db.execute("DROP TABLE IF EXISTS products")  # past_orders is slow to fill and never changes
        for service in ORDER:
            self._launch(service)
            self._wait_until_ready(service)
        self._running = True
        threading.Thread(target=self._restart_crashed, daemon=True).start()

    def _restart(self, service: str) -> None:
        with self._lock:
            self._halt(service)
            self._launch(service)

    def stop(self) -> None:
        self._running = False
        with self._lock:
            for service in list(self.processes):
                self._halt(service)
