"""FR-03: exact, semantic and borderline duplicate linking (design doc section 3, flowchart 2).

  1. pre-filter: same service, same location, within the time window, category in the top-2 predictions,
     and the same operator (if the operator is unknown on either side, the best possible link is "possible")
  2. exact: same normalized text + service                          -> "exact"
  3. cosine >= t_high                                               -> "likely" (no LLM)
  4. t_low <= cosine < t_high                                       -> LLM verifier: yes -> "related",
                                                                       no/unsure/LLM off -> "possible" (shown, not clustered)
The LLM can never create a link the filter rejected. Candidates are sorted by (similarity, id) so the
result does not depend on insertion order (T-09).
"""
from __future__ import annotations

import itertools

from backend.triage import config, verifier
from backend.triage.index import ComplaintIndex, Entry
from backend.triage.schema import RelatedLink

_cluster_seq = itertools.count(1)


def new_cluster_id(index: ComplaintIndex) -> str:
    used = {e.cluster_id for e in index.entries if e.cluster_id}
    while True:
        cid = f"CL-{next(_cluster_seq):04d}"
        if cid not in used:
            return cid


def candidates(e: Entry, top2: list[str], index: ComplaintIndex) -> list[Entry]:
    out = []
    for x in index.entries:
        if x.complaint_id == e.complaint_id or not e.location or not e.service:
            continue
        if x.service != e.service or x.location != e.location or x.category not in top2:
            continue
        if abs((x.timestamp - e.timestamp).total_seconds()) / 3600 > config.LINK_WINDOW_HOURS:
            continue
        if e.operator and x.operator and e.operator != x.operator:
            continue
        out.append(x)
    return out


def link(e: Entry, top2: list[str], index: ComplaintIndex, use_llm: bool = True) -> tuple[list[RelatedLink], str | None, bool]:
    """Return (links, cluster_id, joined) where joined says whether e becomes a cluster member."""
    t = config.thresholds()
    scored = []
    for x in candidates(e, top2, index):
        sim = float(e.vector @ x.vector) if e.vector is not None and x.vector is not None else 0.0
        scored.append((sim, x))
    scored.sort(key=lambda p: (-p[0], p[1].complaint_id))

    links: list[RelatedLink] = []
    for sim, x in scored[: config.TOP_K]:
        same_operator_known = bool(e.operator and x.operator)
        if x.exact_key == e.exact_key:
            links.append(RelatedLink(complaint_id=x.complaint_id, similarity=round(sim, 3), link_type="exact"))
        elif sim >= t["t_high"] and same_operator_known:
            links.append(RelatedLink(complaint_id=x.complaint_id, similarity=round(sim, 3), link_type="likely"))
        elif sim >= t["t_low"]:
            verdict, reason = verifier.verify(e.text, x.text, x.complaint_id) if use_llm else ("unsure", "verifier off")
            kind = "related" if verdict == "yes" and same_operator_known else "possible"
            if verdict == "no":
                continue                                   # T-11: verifier says no -> not linked
            links.append(RelatedLink(complaint_id=x.complaint_id, similarity=round(sim, 3), link_type=kind,
                                     verifier_verdict=verdict, verifier_reason=reason))

    confirmed = [lk for lk in links if lk.link_type in ("exact", "likely", "related")]
    if confirmed:
        cid = index.get(confirmed[0].complaint_id).cluster_id or new_cluster_id(index)
        for lk in confirmed:                                # give confirmed partners the same cluster
            other = index.get(lk.complaint_id)
            if other and not other.cluster_id:
                other.cluster_id = cid
        return links, cid, True
    if links:                                               # possible only: show the candidate's cluster, don't join
        return links, index.get(links[0].complaint_id).cluster_id, False
    return links, None, False
