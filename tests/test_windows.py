"""The parts of the Windows build that run on any PC: model, engine requests, updates."""

import base64
import hashlib
import json
import time

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from app import desktop, engine, main, runtime, updater
from app.detect.merge import normal
from app.errors import AppError, ModelUnavailable
from app.providers.llamacpp import LlamaCppProvider

from .deeds import DEEDS

MODEL = b"model bytes " * 1000


def fake_engine(tmp_path, handler, **spec):
    found = engine.Engine(tmp_path / "llama-server", tmp_path / "models",
                          transport=httpx.MockTransport(handler))
    found.spec = {"file": "m.gguf", "url": "https://model.test/m.gguf",
                  "sha256": hashlib.sha256(MODEL).hexdigest(), "size": len(MODEL), **spec}
    return found


def test_model_download_resumes_and_is_checked(tmp_path):
    asked = []

    def handler(request):
        asked.append(request.headers.get("range"))
        start = int(request.headers["range"][6:-1]) if "range" in request.headers else 0
        return httpx.Response(206 if start else 200, content=MODEL[start:])

    found = fake_engine(tmp_path, handler)
    (tmp_path / "models").mkdir()
    (tmp_path / "models" / "m.part").write_bytes(MODEL[:5000])  # an earlier, broken download
    found.download()
    assert asked == ["bytes=5000-"]
    assert found.model_path.read_bytes() == MODEL
    assert not (tmp_path / "models" / "m.part").exists()


def test_model_with_a_wrong_fingerprint_is_thrown_away(tmp_path):
    found = fake_engine(tmp_path, lambda request: httpx.Response(200, content=b"not the model"))
    with pytest.raises(ModelUnavailable) as error:
        found.download()
    assert error.value.key == "err_download"
    assert not found.model_path.exists()
    assert not (tmp_path / "models" / "m.part").exists()


def test_model_needs_disk_space(tmp_path):
    found = fake_engine(tmp_path, lambda request: httpx.Response(200), size=10**15)
    with pytest.raises(ModelUnavailable) as error:
        found.download()
    assert error.value.key == "err_disk"


def test_engine_listens_only_on_this_pc(tmp_path):
    found = fake_engine(tmp_path, lambda request: httpx.Response(200))
    found.port = 5000
    command = found.command(gpu=False)
    assert command[command.index("--host") + 1] == "127.0.0.1"
    assert command[command.index("--n-gpu-layers") + 1] == "0"
    assert "--jinja" in command
    with pytest.raises(ModelUnavailable):
        found.url()  # not started


class Ready:
    def url(self):
        return "http://127.0.0.1:5000"


def test_engine_request_asks_for_json_with_no_reasoning():
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"choices": [
            {"finish_reason": "stop", "message": {"content": '{"items": []}'}}]})

    provider = LlamaCppProvider(Ready(), transport=httpx.MockTransport(handler))
    assert provider.complete("prompt", "text", {"type": "object"}) == '{"items": []}'
    assert seen["temperature"] == 0
    assert seen["chat_template_kwargs"] == {"enable_thinking": False}
    assert seen["response_format"]["json_schema"]["schema"] == {"type": "object"}


def test_engine_answer_cut_short_or_engine_gone():
    cut = httpx.MockTransport(lambda r: httpx.Response(200, json={"choices": [
        {"finish_reason": "length", "message": {"content": '{"items": ['}}]}))
    with pytest.raises(AppError) as error:
        LlamaCppProvider(Ready(), transport=cut).complete("p", "t", {})
    assert error.value.key == "err_model_answer"

    def gone(request):
        raise httpx.ConnectError("refused")

    with pytest.raises(ModelUnavailable) as error:
        LlamaCppProvider(Ready(), transport=httpx.MockTransport(gone)).complete("p", "t", {})
    assert error.value.key == "err_engine"


def test_rules_find_names_while_the_model_downloads(tmp_path, monkeypatch):
    found = fake_engine(tmp_path, lambda request: httpx.Response(200))
    found.state = "downloading"
    monkeypatch.setattr(engine, "ENGINE", found)
    monkeypatch.setattr(engine, "get", lambda: found)
    client = TestClient(main.app, base_url="http://127.0.0.1")
    deed = DEEDS["contract_vanzare"]
    answer = client.post("/api/detect", data={
        "switches": json.dumps({"nume": True, "adresa": True, "cnp": True, "serie": True, "numar": True}),
        "model": "local", "job_id": ""},
        files={"files": ("a.docx", open("tests/fixtures/contract_vanzare.docx", "rb").read())}).json()
    entry = answer["files"][0]
    assert entry["error"] is None
    assert [w["key"] for w in entry["warnings"]] == ["warn_rules_only"]
    texts = {normal(i["text"]) for i in entry["items"]}
    assert {normal(n) for n in deed["names"]} <= texts
    status = client.get("/api/status").json()
    assert status["app"] == "anonimizator" and status["model"]["state"] == "downloading"
    assert client.get("/api/health").json()["ok"] is True


# Updates

def signed(info: dict, key: Ed25519PrivateKey) -> tuple[bytes, bytes]:
    manifest = json.dumps(info).encode()
    return manifest, base64.b64encode(key.sign(manifest))


def public_hex(key: Ed25519PrivateKey) -> str:
    return key.public_key().public_bytes(serialization.Encoding.Raw,
                                         serialization.PublicFormat.Raw).hex()


def test_versions():
    assert updater.newer("v1.0.1", "1.0.0")
    assert updater.newer("1.10.0", "1.9.9")
    assert not updater.newer("1.0.0", "1.0.0")
    assert not updater.newer("0.9.0", "1.0.0")
    assert not updater.newer("1.0.1", "0.0.0-dev")  # a developer's copy never updates
    assert not updater.newer("latest", "1.0.0")


def test_only_the_project_key_is_trusted():
    key, other = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    info = {"version": "1.0.1", "file": "Anonimizator-Setup-1.0.1.exe", "sha256": "a" * 64}
    manifest, signature = signed(info, key)
    assert updater.verify(manifest, signature, public_hex(key)) == info
    assert updater.verify(manifest, signature, public_hex(other)) is None
    assert updater.verify(manifest.replace(b"1.0.1", b"9.0.1"), signature, public_hex(key)) is None
    bad_name = {**info, "file": "..\\..\\evil.exe"}
    assert updater.verify(*signed(bad_name, key), public_hex(key)) is None


def release_server(key, installer: bytes, version="1.0.1", sha=None):
    info = {"version": version, "file": f"Anonimizator-Setup-{version}.exe",
            "sha256": sha or hashlib.sha256(installer).hexdigest()}
    manifest, signature = signed(info, key)

    def handler(request):
        url = str(request.url)
        if url == updater.LATEST:
            return httpx.Response(200, content=manifest)
        if url == updater.LATEST + ".sig":
            return httpx.Response(200, content=signature)
        if url.endswith(info["file"]) and f"/v{version}/" in url:
            return httpx.Response(200, content=installer)
        return httpx.Response(404)
    return httpx.MockTransport(handler)


def test_update_is_downloaded_and_checked(tmp_path, monkeypatch):
    key = Ed25519PrivateKey.generate()
    monkeypatch.setattr(updater, "PUBLIC_KEY", public_hex(key))
    monkeypatch.setattr(updater, "VERSION", "1.0.0")
    found = updater.Updater(transport=release_server(key, b"installer"))
    target = found.check()
    assert target.read_bytes() == b"installer" and found.ready == target

    stale = updater.Updater(transport=release_server(key, b"installer", version="1.0.0"))
    assert stale.check() is None  # not newer

    swapped = updater.Updater(transport=release_server(key, b"other", sha="b" * 64, version="1.0.2"))
    assert swapped.check() is None  # the file is not the one that was signed
    assert not list((tmp_path / "data" / "actualizari").glob("*1.0.2*"))


def test_update_waits_until_nothing_is_being_done(monkeypatch):
    monkeypatch.setattr(runtime, "active_requests", 1)
    assert not runtime.idle()
    monkeypatch.setattr(runtime, "active_requests", 0)
    monkeypatch.setattr(runtime, "page_busy", True)
    assert not runtime.idle()
    monkeypatch.setattr(runtime, "page_busy", False)
    assert runtime.idle()


def test_app_closes_with_its_window_but_not_on_a_reload(monkeypatch):
    shown = desktop.Desktop()
    shown.window = None
    monkeypatch.setattr(runtime, "update_state", None)
    monkeypatch.setattr(runtime, "active_requests", 0)
    monkeypatch.setattr(runtime, "page_busy", False)
    now = time.monotonic()
    monkeypatch.setattr(runtime, "last_ping", now - 20)
    monkeypatch.setattr(runtime, "closing_at", now - 18)
    assert shown.should_close()          # closed, and did not come back
    monkeypatch.setattr(runtime, "last_ping", now - 1)
    assert not shown.should_close()      # reloaded: it said it is open again
    monkeypatch.setattr(runtime, "closing_at", 0.0)
    monkeypatch.setattr(runtime, "last_ping", now - desktop.BROWSER_SILENCE - 1)
    assert shown.should_close()          # a browser tab that went quiet
    monkeypatch.setattr(runtime, "update_state", "installing")
    assert not shown.should_close()      # the update closes it itself
