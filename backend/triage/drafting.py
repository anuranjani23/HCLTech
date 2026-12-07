"""FR-06: constrained drafting.

Retrieval decides what's true, rules decide what to do, the LLM only decides how to say it.
  1. needs a clarifying question, or no evidence -> template (no LLM)
  2. else the LLM sees ONLY the masked complaint, the retrieved evidence (with IDs) and the action
  3. its JSON is validated: draft is a string, cited IDs are a subset of retrieved IDs (T-14)
  4. safety.check() must pass
  5. any failure -> the template for this action, flagged (T-13)
"""
from __future__ import annotations

from pathlib import Path

from backend.triage import llm, safety, templates

PROMPT = (Path(__file__).parent / "prompts" / "draft.txt").read_text(encoding="utf-8")


def draft(*, text: str, language: str, action_key: str, action_label: str, evidence: list, question: str | None,
          complaint_id: str, use_llm: bool = True) -> dict:
    retrieved = [e.source_id for e in evidence]
    snippets = [e.snippet + " " + e.customer_steps for e in evidence]
    attempts = []

    if use_llm and evidence and action_key not in ("clarify", "route_to_human"):
        ev = "\n".join(f"[{e.source_id}] {e.title}: {e.snippet}" for e in evidence)
        out = llm.call_json(PROMPT.format(language=language, complaint=text, action=action_label, evidence=ev),
                            stage="draft", complaint_id=complaint_id)
        if out and isinstance(out.get("draft"), str):
            cited = [str(c) for c in out.get("cited_ids", []) if isinstance(c, (str, int))]
            ok, reasons = safety.check(out["draft"], text, snippets, cited, retrieved)
            if ok:
                return {"text": out["draft"].strip(), "generator": "llm", "cited_ids": cited, "safety_passed": True, "safety_reasons": []}
            attempts = reasons
        elif out is not None:
            attempts = ["invalid LLM output"]

    tpl, cited = templates.render(action_key, language, evidence, question)
    ok, reasons = safety.check(tpl, text, snippets, cited, retrieved)
    return {"text": tpl, "generator": "template", "cited_ids": cited, "safety_passed": ok,
            "safety_reasons": (["LLM draft blocked: " + "; ".join(attempts)] if attempts else []) + reasons}
