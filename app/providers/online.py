"""Online model: the Claude API. The only place where data leaves the PC."""

import time

import httpx

from ..errors import AppError, ModelUnavailable

URL = "https://api.anthropic.com"
_RETRY = {429, 500, 502, 503, 504, 529}


class OnlineProvider:
    chunk_size = 20000

    def __init__(self, api_key: str, model: str, transport: httpx.BaseTransport | None = None):
        if not api_key:
            raise ModelUnavailable("err_key")
        self.model = model
        self.client = httpx.Client(
            base_url=URL, transport=transport, timeout=httpx.Timeout(300, connect=15),
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2026-10-21",
            },
        )

    def _request(self, method: str, path: str, **kwargs) -> dict:
        for attempt in range(3):
            try:
                response = self.client.request(method, path, **kwargs)
            except httpx.HTTPError as exc:
                raise ModelUnavailable("err_online") from exc
            if response.status_code in (401, 403):
                raise ModelUnavailable("err_key")
            if response.status_code == 200:
                return response.json()
            if response.status_code not in _RETRY or attempt == 2:
                break
            time.sleep(2 ** (attempt + 1))
        raise ModelUnavailable("err_online")

    def check(self) -> None:
        self._request("GET", f"/v1/models/{self.model}")

    def complete(self, prompt: str, text: str, schema: dict) -> str:
        # No temperature: this API version rejects it. The schema and the check in
        # llm.parse_answer keep the answer strict instead.
        body = self._request(
            "POST", "/v1/messages",
            # If a safety filter wrongly declines a deed, the API retries it on
            # another model of the same provider.
            headers={"anthropic-beta": "server-side-fallback-2026-07-01"},
            json={
                "model": self.model,
                "max_tokens": 16000,
                "fallbacks": "default",
                "output_config": {
                    "effort": "medium",
                    "format": {"type": "json_schema", "schema": schema},
                },
                "system": prompt,
                "messages": [{"role": "user", "content": text}],
            },
        )
        if body.get("stop_reason") != "end_turn":  # refusal or cut short
            raise AppError("err_model_answer")
        return "".join(b["text"] for b in body.get("content", []) if b.get("type") == "text")
