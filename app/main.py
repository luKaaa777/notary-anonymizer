"""Routes and job handling. The server listens on this PC only.

Uploaded files live in memory, in `JOBS`, until the result is downloaded, the notary
leaves the page or the app is closed. The app writes no copies of them.
"""

import io
import json
import re
import socket
import sys
import threading
import time
import unicodedata
import uuid
import webbrowser
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from urllib.parse import quote, urlsplit

import uvicorn
from fastapi import BackgroundTasks, FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import config, engine, runtime
from .detect import llm
from .detect.people import detect_people
from .detect.merge import MANUAL, NAME, TYPES, build_items, context, find_manual, find_spans
from .errors import AppError, ModelUnavailable
from .version import VERSION
from .handlers import docx_handler, pdf_handler
from .providers.llamacpp import LlamaCppProvider
from .providers.ollama import OllamaProvider
from .providers.online import OnlineProvider

STATIC = Path(__file__).parent / "static"
HANDLERS = {".docx": docx_handler, ".pdf": pdf_handler}
LOCAL_HOSTS = ["127.0.0.1", "localhost"]
JOB_LIFETIME = 12 * 3600

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
# Only pages served from this PC may talk to the app, whatever site is open next to it.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)


@dataclass
class StoredFile:
    name: str
    data: bytes
    text: str


@dataclass
class Job:
    files: dict[str, StoredFile] = field(default_factory=dict)
    created: float = field(default_factory=time.monotonic)


JOBS: dict[str, Job] = {}


WORK = {"/api/detect", "/api/apply"}


@app.middleware("http")
async def guard(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).hostname not in LOCAL_HOSTS:
        return Response(status_code=403)
    working = request.url.path in WORK
    if working:
        runtime.begin()  # an update waits until this is done
    try:
        response = await call_next(request)
    finally:
        if working:
            runtime.end()
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
    return response


@app.exception_handler(AppError)
async def app_error(_: Request, exc: AppError):
    return JSONResponse({"error": exc.as_dict()}, status_code=422)


@app.exception_handler(Exception)
async def unexpected_error(_: Request, exc: Exception):
    return JSONResponse({"error": {"key": "err_unexpected", "params": {}}}, status_code=500)


def make_provider(model: str):
    settings = config.load()
    if model == "online":
        return OnlineProvider(settings["api_key"], settings["online_model"])
    local = engine.get()
    if local is not None:
        return LlamaCppProvider(local)
    return OllamaProvider(settings["local_model"])


def model_not_ready(model: str) -> bool:
    """The Windows build's model is still downloading or starting."""
    local = engine.get()
    return model == "local" and local is not None and local.state != "ready"


def get_job(job_id: str) -> Job:
    job = JOBS.get(job_id)
    if job is None:
        raise AppError("err_job")
    return job


@app.get("/")
def page():
    return FileResponse(STATIC / "index.html")


@app.post("/api/detect")
def detect(
    files: list[UploadFile] = File(),
    switches: str = Form(),
    model: str = Form("local"),
    job_id: str = Form(""),
):
    """Reads the files and returns what was found in each.

    The page sends one file per call with the same `job_id`, so it can show progress.
    """
    chosen = json.loads(switches)
    active = {t: chosen.get(t) is True for t in TYPES}

    for old in [k for k, j in JOBS.items() if time.monotonic() - j.created > JOB_LIFETIME]:
        JOBS.pop(old, None)
    if job_id:
        job = get_job(job_id)
    else:
        job_id, job = uuid.uuid4().hex, Job()

    results = []
    for upload in files:
        name = PurePosixPath((upload.filename or "").replace("\\", "/")).name
        result = {"id": uuid.uuid4().hex, "name": name, "error": None, "warnings": [], "items": []}
        try:
            handler = HANDLERS.get(Path(name).suffix.lower())
            if handler is None:
                raise AppError("err_type", nume=name)
            data = upload.file.read()
            text, result["warnings"] = handler.extract(data)
            hits = []
            if any(active[t] for t in llm.MODEL_TYPES):
                if model_not_ready(model):
                    # The rules still find most names; the notary is told to look closer.
                    hits = detect_people(text, active, None)
                    result["warnings"].append({"key": "warn_rules_only", "params": {}})
                else:
                    hits = detect_people(text, active, make_provider(model))
            result["items"] = build_items(text, active, hits)
            job.files[result["id"]] = StoredFile(name, data, text)
        except ModelUnavailable:
            raise
        except AppError as exc:
            result["error"] = exc.as_dict()
        results.append(result)

    JOBS[job_id] = job
    return {"job_id": job_id, "files": results}


class FindRequest(BaseModel):
    job_id: str
    file_id: str
    text: str


@app.post("/api/find")
def find(request: FindRequest):
    """Looks up a text typed in by hand, so the notary sees at once if it is there."""
    stored = get_job(request.job_id).files.get(request.file_id)
    if stored is None:
        raise AppError("err_job")
    value = " ".join(request.text.split())
    spans = find_manual(stored.text, value)
    if not spans:
        raise AppError("err_not_found", text=value)
    return {"type": MANUAL, "text": value, "count": len(spans),
            "context": context(stored.text, spans[0])}


class Item(BaseModel):
    type: str
    text: str


class ApplyFile(BaseModel):
    id: str
    items: list[Item]


class ApplyRequest(BaseModel):
    job_id: str
    files: list[ApplyFile]


@app.post("/api/apply")
def apply(request: ApplyRequest, background: BackgroundTasks):
    """Hides the kept items and returns one file, or a .zip for several."""
    job = get_job(request.job_id)
    outputs: dict[str, bytes] = {}
    for wanted in request.files:
        stored = job.files.get(wanted.id)
        if stored is None:
            raise AppError("err_job")
        items = [item.model_dump() for item in wanted.items if item.text.strip()]
        suffix = Path(stored.name).suffix
        try:
            result = HANDLERS[suffix.lower()].redact(stored.data, items)
        except AppError as exc:
            exc.params.setdefault("nume", stored.name)
            raise
        stem, number = output_stem(stored.name, items), 1
        name = f"{stem}_anonimizat{suffix}"
        while name in outputs:
            number += 1
            name = f"{stem}_anonimizat_{number}{suffix}"
        outputs[name] = result
    if not outputs:
        raise AppError("err_job")

    if len(outputs) == 1:
        name, body = next(iter(outputs.items()))
    else:
        name, buffer = "documente_anonimizate.zip", io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for file_name, data in outputs.items():
                archive.writestr(file_name, data)
        body = buffer.getvalue()

    background.add_task(JOBS.pop, request.job_id, None)
    return Response(body, media_type="application/octet-stream", headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})


def output_stem(name: str, items: list[dict]) -> str:
    """The file name without extension, and without a hidden name in it."""
    stem = unicodedata.normalize("NFC", Path(name).stem)
    # Same length as the stem, so positions match.
    readable = re.sub(r"[_\-.]", " ", stem)
    for item in items:
        if item["type"] not in (NAME, MANUAL):
            value = item["text"]
        else:
            value = re.sub(r"[-.]", " ", item["text"])
        for start, end in reversed(find_spans(readable, value)):
            stem = stem[:start] + stem[end:]
            readable = readable[:start] + readable[end:]
    stem = re.sub(r"([_\-. ])[_\-. ]+", r"\1", stem).strip("_-. ")
    return stem or "document"


class DiscardRequest(BaseModel):
    job_id: str


@app.post("/api/discard")
def discard(request: DiscardRequest):
    """Forgets the files when the notary goes back or closes the page."""
    JOBS.pop(request.job_id, None)
    return {"ok": True}


@app.get("/api/health")
def health(model: str = "local"):
    if model_not_ready(model) and engine.get().state != "error":
        return {"ok": True, "error": None}  # the page shows the download instead
    try:
        make_provider(model).check()
    except AppError as exc:
        return {"ok": False, "error": exc.as_dict()}
    return {"ok": True, "error": None}


class Settings(BaseModel):
    local_model: str | None = None
    api_key: str | None = None


@app.get("/api/settings")
def read_settings():
    settings = config.load()
    return {"local_model": settings["local_model"], "api_key_set": bool(settings["api_key"]),
            "bundled_model": engine.get() is not None, "version": VERSION}


@app.get("/api/status")
def status():
    """For the page: the model download, an update about to restart the app."""
    local = engine.get()
    return {"app": "anonimizator", "version": VERSION, "update": runtime.update_state,
            "model": local.status() if local else None}


class Alive(BaseModel):
    busy: bool = False


@app.post("/api/alive")
def alive(request: Alive):
    """The page says every few seconds that it is open, and whether it has work."""
    runtime.ping(request.busy)
    return {"ok": True}


@app.post("/api/closing")
def closing():
    runtime.closing()
    return {"ok": True}


@app.post("/api/settings")
def write_settings(settings: Settings):
    changes = {k: v.strip() for k, v in settings.model_dump().items() if v is not None}
    config.save(changes)
    return read_settings()


app.mount("/static", StaticFiles(directory=STATIC), name="static")


def free_port(preferred: int = 8765) -> int:
    for port in (preferred, 0):
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
                return probe.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("no free port")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # ș, ț on a Windows console
    port = free_port()
    url = f"http://127.0.0.1:{port}/"
    print(f"Aplicația rulează la {url}\nPentru a o opri, închideți această fereastră.", flush=True)
    threading.Timer(1.0, webbrowser.open, [url]).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
