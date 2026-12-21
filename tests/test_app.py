import io
import json
import os
import re
import stat
import zipfile
from urllib.parse import unquote

import docx
import pytest
from docx.oxml import OxmlElement
from fastapi.testclient import TestClient

from app import main
from app.errors import ModelUnavailable
from app.version import VERSION

from .deeds import DEEDS, hidden_strings
from .make_fixtures import FIXTURES
from .test_docx import assert_gone, save
from .test_pdf import squeeze

ALL_ON = dict.fromkeys(("nume", "adresa", "cnp", "serie", "numar"), True)


class PerfectModel:
    """Returns the right answer for the fake deeds, so only the app is tested."""

    chunk_size = 100_000

    def complete(self, prompt, text, schema):
        items = []
        for deed in DEEDS.values():
            items += [{"type": "nume", "text": n} for n in deed["names"]]
            items += [{"type": "adresa", "text": a} for a in deed["addresses"]]
        wanted = schema["properties"]["items"]["items"]["properties"]["type"]["enum"]
        return json.dumps({"items": [i for i in items if i["type"] in wanted]})


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("ANONIMIZATOR_CONFIG", str(tmp_path / "folder" / "config.json"))
    monkeypatch.setattr(main, "make_provider", lambda model: PerfectModel())
    main.JOBS.clear()
    return TestClient(main.app, base_url="http://127.0.0.1")


def detect(client, names, switches=ALL_ON, job_id=""):
    files = [("files", (n, d)) for n, d in names.items()]
    return client.post("/api/detect", files=files, data={
        "switches": json.dumps(switches), "model": "local", "job_id": job_id})


def keep_all(job):
    return {"job_id": job["job_id"], "files": [
        {"id": f["id"], "items": [{"type": i["type"], "text": i["text"]} for i in f["items"]]}
        for f in job["files"] if not f["error"]]}


def filename(response):
    return unquote(response.headers["content-disposition"].split("UTF-8''")[1])


def test_five_files_give_one_zip_in_the_original_formats(client):
    names = ["contract_vanzare.docx", "contract_vanzare.pdf", "procura_speciala.docx",
             "certificat_mostenitor.pdf", "certificat_mostenitor.docx"]
    job = detect(client, {n: (FIXTURES / n).read_bytes() for n in names}).json()
    response = client.post("/api/apply", json=keep_all(job))
    assert response.status_code == 200 and filename(response).endswith(".zip")
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.namelist() == [n.replace(".", "_anonimizat.") for n in names]
        for name in names:
            data = archive.read(name.replace(".", "_anonimizat."))
            strings = hidden_strings(DEEDS[name.split(".")[0]])
            if name.endswith(".docx"):
                assert_gone(data, strings)
            else:
                text = squeeze(main.pdf_handler.extract(data)[0])
                assert not [s for s in strings if squeeze(s) in text]


def test_one_file_comes_back_alone_and_nothing_is_kept(client):
    job = detect(client, {"contract_vanzare.pdf": (FIXTURES / "contract_vanzare.pdf").read_bytes()}).json()
    assert list(main.JOBS) == [job["job_id"]]
    response = client.post("/api/apply", json=keep_all(job))
    assert filename(response) == "contract_vanzare_anonimizat.pdf"
    assert response.content.startswith(b"%PDF")
    assert main.JOBS == {}
    assert client.post("/api/apply", json=keep_all(job)).json()["error"]["key"] == "err_job"


@pytest.mark.parametrize("off", list(ALL_ON))
@pytest.mark.parametrize("extension", ["docx", "pdf"])
def test_a_switch_turned_off_leaves_that_type_untouched(client, off, extension):
    name = f"contract_vanzare.{extension}"
    job = detect(client, {name: (FIXTURES / name).read_bytes()}, {**ALL_ON, off: False}).json()
    assert {i["type"] for i in job["files"][0]["items"]} == set(ALL_ON) - {off}
    result = client.post("/api/apply", json=keep_all(job)).content
    handler = main.HANDLERS[f".{extension}"]
    text = squeeze(handler.extract(result)[0])
    deed = DEEDS["contract_vanzare"]
    values = {"nume": deed["names"], "adresa": deed["addresses"]}.get(
        off, [v for t, v in deed["ids"] if t == off])
    if off == "serie":
        values = ["seria XV nr", "identitate nr. XB"]
    for value in values:
        assert squeeze(value) in text


def test_files_sent_one_by_one_join_the_same_job(client):
    data = (FIXTURES / "procura_speciala.docx").read_bytes()
    first = detect(client, {"a.docx": data}).json()
    second = detect(client, {"a.docx": data}, job_id=first["job_id"]).json()
    assert second["job_id"] == first["job_id"]
    body = keep_all(first)
    body["files"] += keep_all(second)["files"]
    with zipfile.ZipFile(io.BytesIO(client.post("/api/apply", json=body).content)) as archive:
        assert archive.namelist() == ["a_anonimizat.docx", "a_anonimizat_2.docx"]


def test_refused_files_do_not_stop_the_others(client):
    tracked = docx.Document()
    tracked.add_paragraph("x")._p.append(OxmlElement("w:ins"))
    job = detect(client, {
        "a.txt": b"x", "b.docx": save(tracked),
        "c.docx": (FIXTURES / "procura_speciala.docx").read_bytes()}).json()
    keys = [f["error"] and f["error"]["key"] for f in job["files"]]
    assert keys == ["err_type", "err_tracked", None]
    assert filename(client.post("/api/apply", json=keep_all(job))) == "c_anonimizat.docx"


def test_unticked_item_stays(client):
    job = detect(client, {"c.docx": (FIXTURES / "procura_speciala.docx").read_bytes()}).json()
    body = keep_all(job)
    body["files"][0]["items"] = [
        i for i in body["files"][0]["items"] if i["text"] != "Georgescu Dan-Andrei"]
    text, _ = main.docx_handler.extract(client.post("/api/apply", json=body).content)
    assert "Georgescu Dan-Andrei" in text and "Vasile" not in text


def test_text_added_by_hand(client):
    job = detect(client, {"c.docx": (FIXTURES / "procura_speciala.docx").read_bytes()}, {}).json()
    ask = {"job_id": job["job_id"], "file_id": job["files"][0]["id"]}
    found = client.post("/api/find", json={**ask, "text": " calea  VITAN "}).json()
    assert (found["type"], found["count"], found["context"]["match"]) == ("manual", 1, "Calea Vitan")
    missing = client.post("/api/find", json={**ask, "text": "Nimeni"})
    assert missing.json()["error"] == {"key": "err_not_found", "params": {"text": "Nimeni"}}
    body = {"job_id": job["job_id"], "files": [{"id": ask["file_id"], "items": [
        {"type": "manual", "text": found["text"]}]}]}
    assert_gone(client.post("/api/apply", json=body).content, ["Calea Vitan"])


def test_file_name_loses_the_hidden_name():
    items = [{"type": "nume", "text": "Popescu Ion-Dan"}]
    assert main.output_stem("contract_POPESCU_ION_DAN_2026.docx", items) == "contract_2026"
    assert main.output_stem("Popescu Ion Dan.docx", items) == "document"
    assert main.output_stem("contract.docx", items) == "contract"


def test_rules_find_names_even_when_the_model_finds_nothing(client, monkeypatch):
    class SilentModel(PerfectModel):
        def complete(self, prompt, text, schema):
            return '{"items": []}'
    monkeypatch.setattr(main, "make_provider", lambda model: SilentModel())
    job = detect(client, {"c.docx": (FIXTURES / "procura_speciala.docx").read_bytes()}).json()
    found = {i["text"] for i in job["files"][0]["items"] if i["type"] in ("nume", "adresa")}
    assert "Munteanu Ioana-Cristina" in found
    assert "comuna Voluntari, strada Plopilor numărul 9, județul Ilfov" in found


def test_model_down_stops_with_its_message(client, monkeypatch):
    def down(model):
        raise ModelUnavailable("err_local")
    monkeypatch.setattr(main, "make_provider", down)
    data = {"c.docx": (FIXTURES / "procura_speciala.docx").read_bytes()}
    assert detect(client, data).json()["error"]["key"] == "err_local"
    assert main.JOBS == {}
    assert detect(client, data, {"cnp": True}).status_code == 200  # rules need no model


def test_discard_forgets_the_files(client):
    job = detect(client, {"c.docx": (FIXTURES / "procura_speciala.docx").read_bytes()}).json()
    client.post("/api/discard", json={"job_id": job["job_id"]})
    assert main.JOBS == {}


def test_settings_are_saved_privately_and_the_key_is_never_sent_back(client, tmp_path):
    assert client.get("/api/settings").json()["api_key_set"] is False
    answer = client.post("/api/settings", json={"api_key": " sk-secret ", "local_model": "x"})
    assert answer.json() == {"local_model": "x", "api_key_set": True,
                             "bundled_model": False, "version": VERSION}
    file = tmp_path / "folder" / "config.json"
    assert json.loads(file.read_text())["api_key"] == "sk-secret"
    if os.name != "nt":  # Windows keeps a user's files private by folder, not by mode
        assert stat.S_IMODE(file.stat().st_mode) == 0o600
    client.post("/api/settings", json={"local_model": "y"})
    assert json.loads(file.read_text())["api_key"] == "sk-secret"


def test_other_sites_cannot_use_the_app(client):
    assert client.get("/api/settings", headers={"origin": "https://rau.ro"}).status_code == 403
    assert client.get("/api/settings", headers={"host": "rau.ro"}).status_code == 400
    assert client.get("/docs").status_code == 404


def test_every_string_the_app_uses_exists_and_uses_comma_below():
    raw = (main.STATIC / "ro.json").read_text(encoding="utf-8")
    strings = json.loads(raw)
    assert not set("şţŞŢ") & set(raw)
    used = set()
    for file in [*main.STATIC.glob("*.html"), *main.STATIC.glob("*.js"), *main.STATIC.parent.rglob("*.py")]:
        text = file.read_text(encoding="utf-8")
        used |= set(re.findall(r'"((?:err|warn)_\w+)"', text))
        used |= set(re.findall(r'data-t="(\w+)"', text)) | set(re.findall(r'\bt\("(\w+)"', text))
    assert used <= set(strings)


def test_page_has_no_text_outside_ro_json():
    html = (main.STATIC / "index.html").read_text(encoding="utf-8")
    body = html[html.index("<body>"):]
    assert re.sub(r"<[^>]+>", "", body).strip() == ""
