"""model.py — model client via the evaluator's proxy (krugate/model.py).

In Stage 2 the model is reached ONLY through the evaluator's proxy
(MODEL_BASE_URL / OPENAI_BASE_URL / ANTHROPIC_BASE_URL /
GOOGLE_GEMINI_BASE_URL). Custom API keys, external model servers and web
search are blocked there. Locally, the same client talks to the PLE kit's
model proxy (kit/model_proxy/start.sh, LiteLLM) or any OpenAI-compatible
endpoint set in the environment — so dev runs never need a Google Cloud
billing account.

Pure stdlib (urllib). Token/cost accounting is recorded on the Budget so
the score-vs-cost plot is built from measured numbers, not estimates.
"""

from __future__ import annotations

import json
import os
import urllib.request

DEFAULT_BASE_URL = "http://localhost:4000/v1"  # kit model proxy default


class ModelClient:
    def __init__(self, model: str, base_url: str | None = None,
                 api_key: str | None = None, timeout: float = 600.0):
        self.model = model
        self.base_url = (base_url or os.environ.get("MODEL_BASE_URL")
                         or os.environ.get("OPENAI_BASE_URL")
                         or DEFAULT_BASE_URL).rstrip("/")
        self.api_key = api_key or os.environ.get("MODEL_API_KEY", "not-needed")
        self.timeout = timeout
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0

    def chat(self, messages: list, temperature: float = 0.2,
             max_tokens: int = 8192) -> str:
        """One chat completion. Returns the assistant text; raises on HTTP error."""
        body = json.dumps({
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }).encode()
        req = urllib.request.Request(
            self.base_url + "/chat/completions", data=body,
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.api_key}"},
            method="POST")
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode())
        usage = data.get("usage", {})
        self.calls += 1
        self.input_tokens += int(usage.get("prompt_tokens", 0))
        self.output_tokens += int(usage.get("completion_tokens", 0))
        return data["choices"][0]["message"]["content"]
