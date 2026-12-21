"""Local model, through the Ollama server on this PC."""

import httpx

from ..errors import AppError, ModelUnavailable

# Fixed to this PC on purpose: "Local" promises that nothing leaves it.
URL = "http://127.0.0.1:11434"


class OllamaProvider:
    chunk_size = 3000

    def __init__(self, model: str, transport: httpx.BaseTransport | None = None):
        self.model = model
        # trust_env=False: a system proxy must never see these requests.
        self.client = httpx.Client(
            base_url=URL, trust_env=False, transport=transport,
            timeout=httpx.Timeout(900, connect=5),
        )

    def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        try:
            response = self.client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise ModelUnavailable("err_local") from exc
        if response.status_code == 404:
            raise ModelUnavailable("err_local_model", nume=self.model)
        if response.status_code != 200:
            raise ModelUnavailable("err_local")
        return response

    def _thinks(self) -> bool:
        """Whether the model reasons before answering. That is turned off: on a PC
        without a graphics card it makes each answer several times slower."""
        if not hasattr(self, "_thinking"):
            shown = self._request("POST", "/api/show", json={"model": self.model}).json()
            self._thinking = "thinking" in shown.get("capabilities", [])
        return self._thinking

    def check(self) -> None:
        names = [m["name"] for m in self._request("GET", "/api/tags").json().get("models", [])]
        if self.model not in names and f"{self.model}:latest" not in names:
            raise ModelUnavailable("err_local_model", nume=self.model)

    def complete(self, prompt: str, text: str, schema: dict) -> str:
        request = {
            "model": self.model,
            "stream": False,
            "format": schema,
            "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 3000},
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": text},
            ],
        }
        if self._thinks():
            request["think"] = False
        body = self._request("POST", "/api/chat", json=request).json()
        if body.get("done_reason") == "length":
            raise AppError("err_model_answer")
        return body.get("message", {}).get("content", "")
