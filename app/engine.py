"""The local model of the Windows build: downloaded once, run by llama.cpp on this PC.

The engine (llama-server) ships with the installer; the model file is too big for it
and is downloaded on first start, checked against its known fingerprint, and kept in
the user's data folder. Until it is ready, names and addresses come from the rules.
"""

import hashlib
import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import httpx

from . import paths
from .errors import ModelUnavailable

MODEL = {
    "file": "Qwen3-8B-Q4_K_M.gguf",
    # A fixed revision, so the file always matches the fingerprint below.
    "url": "https://huggingface.co/Qwen/Qwen3-8B-GGUF/resolve/"
           "7c41481f57cb95916b40956ab2f0b139b296d974/Qwen3-8B-Q4_K_M.gguf",
    "sha256": "d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785",
    "size": 5027783488,
}
CONTEXT = 8192
RETRY_AFTER = 60  # seconds between download attempts
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Engine:
    """Downloads the model, then keeps llama-server running while the app runs."""

    def __init__(self, server: Path, models: Path, transport: httpx.BaseTransport | None = None):
        self.server = server
        self.models = models
        self.spec = dict(MODEL)
        self.transport = transport
        self.state = "missing"  # missing, downloading, starting, ready, error
        self.error: str | None = None
        self.done = 0
        self.process: subprocess.Popen | None = None
        self.port = 0
        self._stop = threading.Event()
        self._lock = threading.Lock()

    # What the page shows.
    def status(self) -> dict:
        size = self.spec["size"] or 1
        return {
            "state": self.state,
            "error": self.error,
            "percent": min(99, int(self.done * 100 / size)) if self.state == "downloading" else None,
        }

    @property
    def model_path(self) -> Path:
        return self.models / self.spec["file"]

    def url(self) -> str:
        """The engine's address, or why it cannot answer yet."""
        if self.state == "ready" and self.process and self.process.poll() is None:
            return f"http://127.0.0.1:{self.port}"
        raise ModelUnavailable(self.error or "err_model_not_ready")

    def start(self) -> None:
        threading.Thread(target=self._run, name="engine", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
        with self._lock:
            if self.process and self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(10)
                except subprocess.TimeoutExpired:
                    self.process.kill()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                if not self.model_path.is_file():
                    self.download()
                self.launch()
                return
            except ModelUnavailable as exc:
                self.state, self.error = "error", exc.key
                if exc.key in ("err_disk", "err_engine"):
                    return  # trying again will not help
            self._stop.wait(RETRY_AFTER)

    # The model file.
    def download(self) -> None:
        spec = self.spec
        self.models.mkdir(parents=True, exist_ok=True)
        part = self.model_path.with_suffix(".part")
        have = part.stat().st_size if part.exists() else 0
        needed = max(spec["size"] - have, 0) + 200 * 1024 * 1024
        if shutil.disk_usage(self.models).free < needed:
            raise ModelUnavailable("err_disk", gb=round(spec["size"] / 1e9 + 0.5))
        self.state, self.error, self.done = "downloading", None, have
        headers = {"Range": f"bytes={have}-"} if have else {}
        try:
            with httpx.Client(follow_redirects=True, transport=self.transport,
                              timeout=httpx.Timeout(60, connect=20)) as client:
                with client.stream("GET", spec["url"], headers=headers) as response:
                    if have and response.status_code == 200:
                        have = 0  # the server sent the whole file again
                    elif response.status_code not in (200, 206):
                        raise ModelUnavailable("err_download")
                    with open(part, "ab" if have else "wb") as out:
                        self.done = have
                        for block in response.iter_bytes(1024 * 1024):
                            if self._stop.is_set():
                                raise ModelUnavailable("err_download")
                            out.write(block)
                            self.done += len(block)
        except httpx.HTTPError as exc:
            raise ModelUnavailable("err_download") from exc

        digest = hashlib.sha256()
        with open(part, "rb") as stored:
            for block in iter(lambda: stored.read(8 * 1024 * 1024), b""):
                digest.update(block)
        if digest.hexdigest() != spec["sha256"]:
            part.unlink(missing_ok=True)  # damaged or not the right file: start over
            raise ModelUnavailable("err_download")
        part.replace(self.model_path)

    # The engine.
    def command(self, gpu: bool) -> list[str]:
        return [
            str(self.server), "--model", str(self.model_path),
            "--host", "127.0.0.1", "--port", str(self.port),
            "--ctx-size", str(CONTEXT), "--parallel", "1", "--jinja",
            "--n-gpu-layers", "99" if gpu else "0",
        ]

    def launch(self) -> None:
        self.state, self.error = "starting", None
        log = paths.data_dir() / "motor.txt"
        # With the graphics card first; some cards' drivers fail, the processor never does.
        for gpu in (True, False):
            if self._stop.is_set():
                return
            with self._lock:
                self.port = _free_port()
                with open(log, "w", encoding="utf-8", errors="replace") as out:
                    self.process = subprocess.Popen(
                        self.command(gpu), stdout=out, stderr=subprocess.STDOUT,
                        stdin=subprocess.DEVNULL, creationflags=_NO_WINDOW)
            if self._wait_until_loaded():
                self.state = "ready"
                return
            self.stop_process()
        raise ModelUnavailable("err_engine")

    def _wait_until_loaded(self, limit: float = 600) -> bool:
        end = time.monotonic() + limit
        with httpx.Client(trust_env=False, timeout=5) as client:
            while time.monotonic() < end and not self._stop.is_set():
                if self.process.poll() is not None:
                    return False
                try:
                    if client.get(f"http://127.0.0.1:{self.port}/health").status_code == 200:
                        return True
                except httpx.HTTPError:
                    pass
                time.sleep(1)
        return False

    def stop_process(self) -> None:
        with self._lock:
            if self.process and self.process.poll() is None:
                self.process.kill()
                self.process.wait()


ENGINE: Engine | None = None


def get() -> Engine | None:
    """The engine, on a build that ships one; None where Ollama is used instead."""
    global ENGINE
    if ENGINE is None:
        server = paths.llama_server()
        if server is not None:
            ENGINE = Engine(server, paths.data_dir() / "modele")
    return ENGINE
