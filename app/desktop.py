"""The Windows program: the app in its own window, the model engine, and updates.

    Anonimizator.exe                     the app, in a window of its own
    Anonimizator.exe --smoke out.json F  the build's test: reads and anonymizes F
                                         through the installed app, with no window
"""

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import uvicorn

from . import engine, paths, runtime, updater
from .main import app, free_port

# How long after the page said it is closing the app waits for it to come back
# (a reload says "closing" too), and, in a browser tab, how long without news.
CLOSE_GRACE = 15
BROWSER_SILENCE = 300


def port_file() -> Path:
    return paths.data_dir() / "port.txt"


def running_instance() -> str | None:
    """The address of an app already running for this user, if there is one."""
    try:
        url = f"http://127.0.0.1:{int(port_file().read_text())}/"
        answer = httpx.get(url + "api/status", timeout=2, trust_env=False).json()
        return url if answer.get("app") == "anonimizator" else None
    except (OSError, ValueError, httpx.HTTPError):
        return None


def edge() -> str | None:
    """Microsoft Edge, which every Windows 10 and 11 has."""
    if os.name != "nt":
        return None
    import winreg
    key = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe"
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, key) as found:
                program = winreg.QueryValue(found, None)
                if Path(program).is_file():
                    return program
        except OSError:
            continue
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if base and (Path(base) / "Microsoft/Edge/Application/msedge.exe").is_file():
            return str(Path(base) / "Microsoft/Edge/Application/msedge.exe")
    return None


def open_window(url: str) -> subprocess.Popen | None:
    """The page in a window of its own, without browser bars; a browser tab otherwise."""
    program = edge()
    if program is None:
        import webbrowser
        webbrowser.open(url)
        return None
    profile = paths.data_dir() / "fereastra"
    return subprocess.Popen([
        program, f"--app={url}", f"--user-data-dir={profile}",
        "--no-first-run", "--no-default-browser-check", "--disable-sync",
        "--hide-crash-restore-bubble", "--window-size=1100,900",
        "--disable-features=Translate,msEdgeSidebarV2,msImplicitSignin,EdgeCollections",
    ])


class Desktop:
    def __init__(self):
        self.server: uvicorn.Server | None = None
        self.window: subprocess.Popen | None = None
        self.engine = engine.get()

    def start_server(self) -> str:
        port = free_port()
        config = uvicorn.Config(app, host="127.0.0.1", port=port, log_config=None,
                                access_log=False, log_level="warning")
        self.server = uvicorn.Server(config)
        threading.Thread(target=self.server.run, name="server", daemon=True).start()
        for _ in range(200):
            if self.server.started:
                break
            time.sleep(0.05)
        port_file().write_text(str(port))
        if self.engine is not None:
            self.engine.start()
        return f"http://127.0.0.1:{port}/"

    def stop(self) -> None:
        if self.engine is not None:
            self.engine.stop()
        if self.window is not None and self.window.poll() is None:
            self.window.terminate()
        if self.server is not None:
            self.server.should_exit = True
        try:
            port_file().unlink()
        except OSError:
            pass

    def restart_for_update(self, installer: Path) -> None:
        """Tells the page, closes everything and lets the installer take over."""
        runtime.update_state = "installing"
        time.sleep(8)  # the page asks for news every few seconds
        self.stop()
        updater.run_installer(installer)
        os._exit(0)

    def should_close(self) -> bool:
        now = time.monotonic()
        if runtime.update_state:
            return False
        if self.window is not None and self.window.poll() is not None:
            return True
        if runtime.closing_at and now - runtime.closing_at > CLOSE_GRACE \
                and runtime.last_ping < runtime.closing_at and runtime.idle():
            return True
        if self.window is None and runtime.last_ping and now - runtime.last_ping > BROWSER_SILENCE:
            return True
        return False

    def run(self) -> None:
        url = self.start_server()
        if paths.FROZEN and paths.WINDOWS:
            updater.Updater().start(self.restart_for_update)
        self.window = open_window(url)
        try:
            while not self.should_close():
                time.sleep(1)
        finally:
            self.stop()


def smoke(report: Path, files: list[Path]) -> int:
    """Reads and anonymizes the given files through the running app, as the page would."""
    desktop = Desktop()
    url = desktop.start_server()
    result = {"version": None, "files": {}, "model": None, "ok": False}
    try:
        with httpx.Client(base_url=url, timeout=900, trust_env=False) as client:
            result["version"] = client.get("/api/status").json()["version"]
            if desktop.engine is not None:
                end = time.monotonic() + 1800
                while desktop.engine.state not in ("ready", "error") and time.monotonic() < end:
                    time.sleep(2)
                result["model"] = desktop.engine.status()
            for file in files:
                found = client.post("/api/detect", data={
                    "switches": json.dumps({k: True for k in ("nume", "adresa", "cnp", "serie", "numar")}),
                    "model": "local", "job_id": ""},
                    files={"files": (file.name, file.read_bytes())}).json()
                entry = found["files"][0]
                summary = {"error": entry["error"], "warnings": [w["key"] for w in entry["warnings"]],
                           "items": [i["type"] for i in entry["items"]]}
                if not entry["error"]:
                    output = client.post("/api/apply", json={"job_id": found["job_id"], "files": [
                        {"id": entry["id"], "items": [{"type": i["type"], "text": i["text"]}
                                                      for i in entry["items"]]}]})
                    summary["output_bytes"] = len(output.content) if output.status_code == 200 else 0
                    summary["output_error"] = None if output.status_code == 200 else output.json()
                result["files"][file.name] = summary
        result["ok"] = all(not f["error"] and f.get("output_bytes") for f in result["files"].values())
    finally:
        desktop.stop()
        report.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if result["ok"] else 1


def main() -> None:
    args = sys.argv[1:]
    if args[:1] == ["--smoke"]:
        sys.exit(smoke(Path(args[1]), [Path(a) for a in args[2:]]))
    existing = running_instance()
    if existing:
        open_window(existing)  # a second start only opens another window
        return
    Desktop().run()


if __name__ == "__main__":
    main()
