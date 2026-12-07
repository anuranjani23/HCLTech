"""LLM wrapper (Ollama or an OpenAI-compatible API). Temperature 0, timeout, JSON-only output.
Returns None on ANY failure, so every caller falls back. Only masked text may be passed in.
Every call is logged through the on_call hook (the app stores it in model_calls)."""
from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request
from typing import Callable

from backend.triage import config

on_call: Callable[[dict], None] | None = None     # set by the app to persist calls
_down_until = 0.0                                   # skip the LLM for a while after a connection failure


def _h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def _post(url: str, body: dict, headers: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=config.LLM_TIMEOUT_S) as r:
        return json.loads(r.read())


def available() -> bool:
    return config.LLM_BACKEND != "none" and time.time() >= _down_until


def call_json(prompt: str, stage: str, complaint_id: str | None = None) -> dict | None:
    global _down_until
    if not available():
        return None
    t0, out, err = time.perf_counter(), None, None
    try:
        if config.LLM_BACKEND == "ollama":
            r = _post(f"{config.OLLAMA_URL}/api/generate", {"model": config.LLM_MODEL, "prompt": prompt, "stream": False,
                                                           "format": "json", "options": {"temperature": 0}}, {})
            text = r["response"]
        else:
            r = _post(f"{config.LLM_API_BASE.rstrip('/')}/chat/completions",
                      {"model": config.LLM_MODEL, "temperature": 0, "response_format": {"type": "json_object"},
                       "messages": [{"role": "user", "content": prompt}]},
                      {"Authorization": f"Bearer {config.LLM_API_KEY}"})
            text = r["choices"][0]["message"]["content"]
        out = json.loads(text)
        if not isinstance(out, dict):
            raise ValueError("LLM did not return a JSON object")
    except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as e:
        err = f"unreachable: {e}"
        _down_until = time.time() + 60          # don't wait on a dead server for every complaint
    except Exception as e:  # noqa: BLE001 - bad JSON, bad shape
        err = f"{type(e).__name__}: {e}"
        out = None
    if on_call:
        on_call({"complaint_id": complaint_id, "stage": stage, "model": config.LLM_MODEL, "prompt_version": config.PROMPT_VERSION,
                 "latency_ms": round((time.perf_counter() - t0) * 1000, 1), "input_hash": _h(prompt),
                 "output_hash": _h(json.dumps(out)) if out else None, "error": err})
    return out
