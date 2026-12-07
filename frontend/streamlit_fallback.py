"""Agent UI (owner: P5). Run: streamlit run frontend/app.py

Works against the API if it is running, otherwise calls the pipeline directly.
"""
import os
import sys
from pathlib import Path

import requests
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from triage.schema import ComplaintIn  # noqa: E402

API = os.getenv("API_URL", "http://localhost:8000")
st.set_page_config(page_title="Complaint Triage", layout="wide")


def call_triage(payload: dict) -> dict:
    try:
        return requests.post(f"{API}/triage", json=payload, timeout=30).json()
    except requests.RequestException:
        from triage import pipeline
        return pipeline.triage(ComplaintIn(**payload)).model_dump()


def post_review(cid: str, disposition: str, text: str) -> None:
    try:
        requests.post(f"{API}/review", json={"complaint_id": cid, "disposition": disposition,
                                             "edited_text": text}, timeout=10)
        st.success(f"Recorded: {disposition}")
    except requests.RequestException:
        st.error("API not running: review not stored")


tab_triage, tab_queue, tab_metrics = st.tabs(["Triage", "Review queue", "Metrics"])

with tab_triage:
    with st.form("intake"):
        text = st.text_area("Complaint text *")
        c1, c2, c3 = st.columns(3)
        channel = c1.selectbox("Channel", ["", "app", "call", "email", "chat", "store"])
        service = c2.selectbox("Service", ["", "mobile_data", "voice", "broadband", "dth", "postpaid", "prepaid"])
        location = c3.text_input("Location")
        submitted = st.form_submit_button("Triage")

    if submitted and text.strip():
        payload = {"text": text, "channel": channel or None, "service": service or None,
                   "location": location or None}
        st.session_state["result"] = call_triage(payload)

    r = st.session_state.get("result")
    if r:
        st.caption("Agent review required. Nothing is sent to the customer.")
        if r.get("stubbed_stages"):
            st.info(f"Stub stages (still being built): {', '.join(r['stubbed_stages'])}")
        if r.get("missing_fields"):
            st.warning(f"Missing: {', '.join(r['missing_fields'])}")

        b1, b2, b3, b4 = st.columns(4)
        b1.metric("Category", r["category"])
        b2.metric("Urgency", r["urgency"])
        b3.metric("Confidence", f"{r['confidence']:.2f}")
        b4.metric("Zero-shot", r.get("zs_category") or "-")

        if r["needs_human"]:
            st.warning(f"Route to human agent: {r.get('needs_human_reason')}. "
                       f"Suggested question: {r.get('clarifying_question')}")

        # TODO (P5): related complaints panel, evidence cards, top terms, urgency reasons
        st.subheader("Suggested action")
        st.write(f"{r['suggested_action']}: {r.get('action_reason', '')}")

        st.subheader("Draft reply")
        st.write("Safety check: " + ("passed" if r["draft_safety_passed"] else "failed, template used"))
        draft = st.text_area("Edit before approving", r["draft_text"], key=r["complaint_id"])
        a, e, j = st.columns(3)
        if a.button("Approve"):
            post_review(r["complaint_id"], "approved", draft)
        if e.button("Save edit"):
            post_review(r["complaint_id"], "edited", draft)
        if j.button("Reject"):
            post_review(r["complaint_id"], "rejected", draft)

with tab_queue:
    st.write("TODO (P5): table from GET /queue")

with tab_metrics:
    st.write("TODO (P5): triage time vs manual baseline, accuracy, precision@k, acceptance, safety pass rate")
