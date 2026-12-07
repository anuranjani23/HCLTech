"""Borderline-band duplicate verifier (FR-03). LLM output is untrusted: schema-checked, and the cited
ID must be the candidate. Invalid output or no LLM -> "unsure" (T-12), which never creates a cluster link."""
from __future__ import annotations

from pathlib import Path

from backend.triage import llm

PROMPT = (Path(__file__).parent / "prompts" / "verifier.txt").read_text(encoding="utf-8")


def verify(new_text: str, candidate_text: str, candidate_id: str) -> tuple[str, str]:
    out = llm.call_json(PROMPT.format(new_text=new_text, candidate_id=candidate_id, candidate_text=candidate_text), stage="verifier")
    if not out:
        return "unsure", "verifier unavailable"
    verdict = str(out.get("verdict", "")).lower()
    if verdict not in {"yes", "no", "unsure"} or out.get("candidate_id") != candidate_id:
        return "unsure", "invalid verifier output"
    return verdict, str(out.get("reason", ""))[:200]
