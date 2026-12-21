import json

import httpx
import pytest

from app.detect import llm, rules
from app.errors import AppError, ModelUnavailable
from app.providers import ollama, online

from .deeds import DEEDS

BOTH = {"nume": True, "adresa": True}


class FakeModel:
    chunk_size = 200

    def __init__(self, *items):
        self.items, self.calls = items, []

    def complete(self, prompt, text, schema):
        self.calls.append((prompt, text, schema))
        return json.dumps({"items": [{"type": t, "text": v} for t, v in self.items]})


def test_invented_strings_and_unwanted_types_are_thrown_away():
    model = FakeModel(("nume", "Popescu Ion"), ("nume", "Vasile Inventat"),
                      ("adresa", "str. Teilor nr. 4"), ("cnp", "Popescu Ion"), ("nume", ","))
    text = "Dl. POPESCU ION, str. Teilor nr. 4"
    assert llm.detect(text, {"nume": True, "adresa": False}, model) == [
        {"type": "nume", "text": "POPESCU ION"}]
    prompt, _, schema = model.calls[0]
    assert "adresa" not in prompt
    assert schema["properties"]["items"]["items"]["properties"]["type"]["enum"] == ["nume"]


def test_no_call_when_names_and_addresses_are_off():
    model = FakeModel()
    assert llm.detect("Dl. POPESCU ION", {"cnp": True}, model) == []
    assert model.calls == []


def test_ids_are_masked_before_sending():
    model = FakeModel(("nume", "POPESCU ION, CNP [CNP_1]"))
    text = "POPESCU ION, CNP 1630615123457, C.I. seria XV nr. 123456; iar CNP 1630615123457"
    hits = llm.detect(text, BOTH, model)
    sent = model.calls[0][1]
    assert sent == "POPESCU ION, CNP [CNP_1], C.I. seria [SERIE_1] nr. [NUMAR_1]; iar CNP [CNP_1]"
    assert hits[0]["text"].startswith("POPESCU ION")


def test_chunks_keep_all_text_and_split_at_paragraphs():
    text = "\n".join(["primul paragraf"] * 30 + ["cuvânt " * 100])
    chunks = llm.split_chunks(text, 200)
    assert all(len(c) <= 200 for c in chunks)
    assert "".join("".join(chunks).split()) == "".join(text.split())


@pytest.mark.parametrize("answer", ["", "nu știu", "{}", '{"items": [{"type": "nume"}]}', "[]"])
def test_a_broken_answer_is_an_error_not_an_empty_list(answer):
    with pytest.raises(AppError) as error:
        llm.parse_answer(answer, "text", ["nume"])
    assert error.value.key == "err_model_answer"


def transport(seen, status=200, body=None):
    def handle(request):
        seen.append(request)
        return httpx.Response(status, json=body or {})
    return httpx.MockTransport(handle)


def test_online_request_never_contains_real_ids():
    seen = []
    body = {"stop_reason": "end_turn", "content": [
        {"type": "thinking", "thinking": ""}, {"type": "text", "text": '{"items": []}'}]}
    provider = online.OnlineProvider("secret", "claude-opus-5-5", transport(seen, body=body))
    for deed in DEEDS.values():
        text = "\n".join(deed["paragraphs"])
        assert llm.detect(text, BOTH, provider) == []
        sent = seen[-1].content.decode() + json.loads(seen[-1].content)["messages"][0]["content"]
        assert "[CNP_1]" in sent and "[SERIE_1]" in sent and "[NUMAR_1]" in sent
        for type_, value in deed["ids"]:
            if type_ != rules.SERIES:
                assert value not in sent
        assert not rules.find_hits(json.loads(seen[-1].content)["messages"][0]["content"])
    assert seen[0].url == "https://api.anthropic.com/v1/messages"
    assert seen[0].headers["x-api-key"] == "secret"


@pytest.mark.parametrize("stop", ["max_tokens", "refusal"])
def test_online_answer_cut_short_is_an_error(stop):
    body = {"stop_reason": stop, "content": [{"type": "text", "text": '{"items": []}'}]}
    with pytest.raises(AppError) as error:
        online.OnlineProvider("k", "m", transport([], body=body)).complete("", "", {})
    assert error.value.key == "err_model_answer"


def test_online_errors(monkeypatch):
    monkeypatch.setattr(online.time, "sleep", lambda _: None)
    for status, key, calls in ((401, "err_key", 1), (400, "err_online", 1), (529, "err_online", 3)):
        seen = []
        with pytest.raises(ModelUnavailable) as error:
            online.OnlineProvider("k", "m", transport(seen, status)).complete("", "", {})
        assert (error.value.key, len(seen)) == (key, calls)
    with pytest.raises(ModelUnavailable) as error:
        online.OnlineProvider("", "m")
    assert error.value.key == "err_key"


@pytest.mark.parametrize("capabilities, think", [(["completion"], None), (["completion", "thinking"], False)])
def test_local_request_and_errors(capabilities, think):
    seen = []
    body = {"message": {"content": '{"items": []}'}, "done_reason": "stop",
            "capabilities": capabilities}
    provider = ollama.OllamaProvider("gemma", transport(seen, body=body))
    assert provider.complete("p", "t", {"type": "object"}) == '{"items": []}'
    sent = json.loads(seen[-1].content)
    assert seen[-1].url.host == "127.0.0.1" and seen[-1].url.path == "/api/chat"
    assert sent["options"]["temperature"] == 0 and sent["format"] == {"type": "object"}
    assert sent.get("think") == think

    with pytest.raises(ModelUnavailable) as error:
        ollama.OllamaProvider("gemma", transport([], 404)).complete("", "", {})
    assert error.value.key == "err_local_model"

    def refuse(request):
        raise httpx.ConnectError("refused")
    with pytest.raises(ModelUnavailable) as error:
        ollama.OllamaProvider("gemma", httpx.MockTransport(refuse)).check()
    assert error.value.key == "err_local"
