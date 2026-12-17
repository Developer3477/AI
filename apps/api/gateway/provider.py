"""Replaceable, loopback-only Ollama adapter."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import urlparse


@dataclass
class Completion:
    text: str
    model: str
    input_tokens: int
    output_tokens: int


class ProviderError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class OllamaProvider:
    def __init__(self, base_url: str = "http://127.0.0.1:11434", model: str = "qwen2.5:0.5b", timeout: float = 120):
        parsed = urlparse(base_url)
        if (parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
                or parsed.username or parsed.password or parsed.path not in {"", "/"} or parsed.query or parsed.fragment):
            raise ValueError("Ollama must be configured as a root loopback HTTP endpoint")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def complete(self, messages: list[dict], max_tokens: int, temperature: float) -> Completion:
        payload = json.dumps({"model": self.model, "messages": messages, "stream": False,
                              "options": {"num_predict": max_tokens, "temperature": temperature}}).encode()
        req = urllib.request.Request(self.base_url + "/api/chat", data=payload,
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            opener = urllib.request.build_opener(_NoRedirect())
            with opener.open(req, timeout=self.timeout) as response:
                data = json.loads(response.read(4 * 1024 * 1024))
        except (OSError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise ProviderError("local model provider is unavailable") from exc
        message = data.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise ProviderError("local model returned an invalid response")
        return Completion(message["content"], str(data.get("model", self.model)),
                          max(0, int(data.get("prompt_eval_count", 0))),
                          max(0, int(data.get("eval_count", 0))))
