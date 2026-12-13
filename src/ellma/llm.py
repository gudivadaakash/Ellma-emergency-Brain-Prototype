"""Tiny OpenAI-compatible chat client built on the standard library.

Both Ollama (http://localhost:11434/v1) and llama.cpp's `llama-server`
(http://localhost:8080/v1) speak this protocol, so one client covers both and the
project keeps zero third-party dependencies.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Dict, Iterator, List

Message = Dict[str, str]


class LLMError(RuntimeError):
    """The local model server is missing, slow, or answered with garbage."""


@dataclass
class LLMConfig:
    base_url: str = field(default_factory=lambda: os.environ.get("ELLMA_LLM_URL", "http://localhost:11434/v1"))
    model: str = field(default_factory=lambda: os.environ.get("ELLMA_MODEL", "llama3.2:3b"))
    timeout: float = 120.0
    temperature: float = 0.2  # low: we want boring, repeatable, grounded answers
    max_tokens: int = 500


class LLMClient:
    def __init__(self, config: LLMConfig = None):
        self.config = config or LLMConfig()

    def _url(self, path: str) -> str:
        return self.config.base_url.rstrip("/") + path

    def is_available(self, timeout: float = 1.5) -> bool:
        try:
            with urllib.request.urlopen(self._url("/models"), timeout=timeout) as resp:
                return 200 <= resp.status < 300
        except (urllib.error.URLError, OSError, ValueError):
            return False

    def _request(self, messages: List[Message], stream: bool):
        payload = {
            "model": self.config.model,
            "messages": messages,
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
            "stream": stream,
        }
        req = urllib.request.Request(
            self._url("/chat/completions"),
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            return urllib.request.urlopen(req, timeout=self.config.timeout)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise LLMError("cannot reach local model at {0}: {1}".format(self.config.base_url, exc))

    def complete(self, messages: List[Message]) -> str:
        with self._request(messages, stream=False) as resp:
            try:
                data = json.loads(resp.read().decode("utf-8"))
                return data["choices"][0]["message"]["content"].strip()
            except (KeyError, IndexError, ValueError) as exc:
                raise LLMError("unexpected response from model server: {0}".format(exc))

    def stream(self, messages: List[Message]) -> Iterator[str]:
        with self._request(messages, stream=True) as resp:
            for raw in resp:
                line = raw.decode("utf-8", errors="replace").strip()
                if not line.startswith("data:"):
                    continue
                chunk = line[5:].strip()
                if chunk == "[DONE]":
                    return
                try:
                    delta = json.loads(chunk)["choices"][0].get("delta", {}).get("content")
                except (KeyError, IndexError, ValueError):
                    continue
                if delta:
                    yield delta
