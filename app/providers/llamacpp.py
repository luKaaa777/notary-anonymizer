"""Local model of the Windows build, through the llama-server that the app runs."""

import httpx

from ..errors import AppError, ModelUnavailable


class LlamaCppProvider:
    chunk_size = 3000

    def __init__(self, engine, transport: httpx.BaseTransport | None = None):
        self.engine = engine
        # trust_env=False: a system proxy must never see these requests.
        self.client = httpx.Client(trust_env=False, transport=transport,
                                   timeout=httpx.Timeout(900, connect=5))

    def check(self) -> None:
        self.engine.url()

    def complete(self, prompt: str, text: str, schema: dict) -> str:
        request = {
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": text},
            ],
            "temperature": 0,
            "max_tokens": 3000,
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": "items", "schema": schema}},
            # Reasoning before answering makes each answer several times slower on a
            # PC without a graphics card, and does not find more names.
            "chat_template_kwargs": {"enable_thinking": False},
        }
        try:
            response = self.client.post(f"{self.engine.url()}/v1/chat/completions", json=request)
        except httpx.HTTPError as exc:
            raise ModelUnavailable("err_engine") from exc
        if response.status_code != 200:
            raise ModelUnavailable("err_engine")
        choice = (response.json().get("choices") or [{}])[0]
        if choice.get("finish_reason") == "length":
            raise AppError("err_model_answer")
        return (choice.get("message") or {}).get("content") or ""
