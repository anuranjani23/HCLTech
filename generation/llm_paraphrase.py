"""OPTIONAL: paraphrase generated complaints with an LLM for more natural variety.

    python -m generation.llm_paraphrase --in data/generated/synthetic_G01.jsonl --n 200

Needs an LLM: a local Ollama (default http://localhost:11434, model qwen2.5:3b-instruct) or an
OpenAI-compatible API (set LLM_BACKEND=openai_compatible, LLM_API_BASE, LLM_API_KEY, LLM_MODEL).
Labels are copied from the source row; the LLM only rewrites the wording, so the label stays
correct by construction. Rows whose paraphrase drifts (empty, too short, wrong script) are dropped.
Writes data/generated/synthetic_<batch>_para.jsonl. Spot-check 20 rows by hand before training.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import urllib.request
from pathlib import Path

from common.io import read_jsonl, write_jsonl
from common.text import detect_language

PROMPT = """Rewrite this Indian telecom customer complaint the way a different customer might write it.
Keep the same problem, operator, place and language ({language}). Keep any phone number, email or account ID exactly.
Do not add new facts. Informal style and small typos are fine. Return only the rewritten complaint.

Complaint: {text}"""


def call_llm(prompt: str) -> str | None:
    backend = os.getenv("LLM_BACKEND", "ollama")
    model = os.getenv("LLM_MODEL", "qwen2.5:3b-instruct")
    try:
        if backend == "ollama":
            body = {"model": model, "prompt": prompt, "stream": False, "options": {"temperature": 0.8}}
            req = urllib.request.Request(os.getenv("OLLAMA_URL", "http://localhost:11434") + "/api/generate",
                                         data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
            return json.loads(urllib.request.urlopen(req, timeout=60).read())["response"].strip()
        body = {"model": model, "temperature": 0.8, "messages": [{"role": "user", "content": prompt}]}
        req = urllib.request.Request(os.getenv("LLM_API_BASE").rstrip("/") + "/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {os.getenv('LLM_API_KEY')}"})
        return json.loads(urllib.request.urlopen(req, timeout=60).read())["choices"][0]["message"]["content"].strip()
    except Exception as e:  # noqa: BLE001
        print("LLM call failed:", e)
        return None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=11)
    a = ap.parse_args()
    rows = [r for r in read_jsonl(Path(a.src)) if not r.get("is_ambiguous")]
    random.Random(a.seed).shuffle(rows)
    out = []
    for r in rows[: a.n]:
        text = call_llm(PROMPT.format(language=r["language"], text=r["text"]))
        if not text or len(text.split()) < 4 or detect_language(text) != r["language"]:
            continue
        out.append({**r, "complaint_id": r["complaint_id"] + "-P", "text": text.strip('"'), "source": r["source"] + "_para",
                    "incident_group": r.get("incident_group")})
    dst = Path(a.src).with_name(Path(a.src).stem + "_para.jsonl")
    write_jsonl(dst, out)
    print(f"Kept {len(out)} paraphrases -> {dst}")


if __name__ == "__main__":
    main()
