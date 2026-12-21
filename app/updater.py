"""Updates of the installed Windows app from the project's GitHub releases.

Every hour the app reads `latest.json` of the newest release. That file names the
version and the installer's SHA-256, and is signed with the project's private key;
only the public key is here. A newer installer is downloaded, its SHA-256 compared,
and it is run silently once no document is being processed. Nothing about the
documents is sent: the requests are plain downloads.
"""

import base64
import hashlib
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from . import paths, runtime
from .version import VERSION

REPO = "luKaaa777/notary-anonymizer"
LATEST = f"https://github.com/{REPO}/releases/latest/download/latest.json"
DOWNLOAD = f"https://github.com/{REPO}/releases/download/v{{version}}/{{file}}"
PUBLIC_KEY = "ebfd93c890870903076f093c356362942f491182b648af2ffb55ea6321bc8eb3"
FIRST_CHECK = 120     # seconds after start
EVERY = 3600          # then hourly
_FILE_NAME = re.compile(r"Anonimizator-Setup-[0-9.]+\.exe")


def parse(version: str) -> tuple[int, ...] | None:
    """(1, 2, 3) for "1.2.3" or "v1.2.3"; None for a build that is not a release."""
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", version.strip())
    return tuple(int(n) for n in match.groups()) if match else None


def newer(candidate: str, current: str | None = None) -> bool:
    new, old = parse(candidate), parse(VERSION if current is None else current)
    return new is not None and old is not None and new > old


def verify(manifest: bytes, signature: bytes, public_key: str | None = None) -> dict | None:
    """The release description, if the project's key signed exactly these bytes."""
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key or PUBLIC_KEY)).verify(
            base64.b64decode(signature.strip(), validate=True), manifest)
        info = json.loads(manifest)
    except (InvalidSignature, ValueError):
        return None
    if not (isinstance(info, dict) and parse(str(info.get("version", "")))
            and _FILE_NAME.fullmatch(str(info.get("file", "")))
            and re.fullmatch(r"[0-9a-f]{64}", str(info.get("sha256", "")))):
        return None
    return info


def log(message: str) -> None:
    """A short note for support: when updates were checked and what happened."""
    file = paths.data_dir() / "jurnal.txt"
    try:
        if file.exists() and file.stat().st_size > 512 * 1024:
            file.replace(file.with_suffix(".vechi.txt"))
        with open(file, "a", encoding="utf-8") as out:
            out.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")
    except OSError:
        pass


class Updater:
    def __init__(self, transport: httpx.BaseTransport | None = None):
        self.transport = transport
        self.ready: Path | None = None   # a checked installer waiting to be run
        self.folder = paths.data_dir() / "actualizari"

    def _client(self) -> httpx.Client:
        return httpx.Client(follow_redirects=True, transport=self.transport,
                            timeout=httpx.Timeout(120, connect=20),
                            headers={"User-Agent": f"Anonimizator/{VERSION}"})

    def check(self) -> Path | None:
        """Downloads a newer signed installer, if there is one, and returns it."""
        with self._client() as client:
            manifest = client.get(LATEST)
            signature = client.get(LATEST + ".sig")
            if manifest.status_code == 404:
                return None  # no release yet
            manifest.raise_for_status()
            signature.raise_for_status()
            info = verify(manifest.content, signature.content)
            if info is None:
                log("actualizare refuzată: semnătura nu este validă")
                return None
            if not newer(info["version"]):
                return None
            self.folder.mkdir(parents=True, exist_ok=True)
            target = self.folder / info["file"]
            if not (target.is_file() and _sha256(target) == info["sha256"]):
                part = target.with_suffix(".part")
                url = DOWNLOAD.format(version=info["version"], file=info["file"])
                with client.stream("GET", url) as response, open(part, "wb") as out:
                    response.raise_for_status()
                    for block in response.iter_bytes(1024 * 1024):
                        out.write(block)
                if _sha256(part) != info["sha256"]:
                    part.unlink(missing_ok=True)
                    log(f"actualizare {info['version']} refuzată: fișier diferit de cel semnat")
                    return None
                part.replace(target)
            log(f"actualizare {info['version']} descărcată")
            self.ready = target
            return target

    def loop(self, restart) -> None:
        """Checks now and then, and hands a ready installer to `restart` when idle."""
        time.sleep(FIRST_CHECK)
        last = 0.0
        while True:
            if self.ready is None and time.monotonic() - last >= EVERY:
                last = time.monotonic()
                try:
                    self.check()
                except (httpx.HTTPError, OSError) as exc:
                    log(f"verificarea actualizărilor a eșuat: {type(exc).__name__}")
            if self.ready is not None and runtime.idle():
                restart(self.ready)
                return
            time.sleep(30)

    def start(self, restart) -> None:
        threading.Thread(target=self.loop, args=(restart,), name="updater", daemon=True).start()


def run_installer(installer: Path) -> None:
    """Starts the installer on its own; it replaces the app and opens it again."""
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(
        [str(installer), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"],
        creationflags=flags, close_fds=True)
    log(f"se instalează {installer.name}")


def _sha256(file: Path) -> str:
    digest = hashlib.sha256()
    with open(file, "rb") as stored:
        for block in iter(lambda: stored.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()
