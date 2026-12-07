"""Mine the supplemental call-centre corpus for extra, weakly labelled complaint text.

    python -m generation.mine_corpus

The corpus (data/raw/telecom_corpus_supplimental.csv) is ~122k turns of English agent/client
calls from a US-style operator, mostly cancellations. It has NO category labels, so it is not
core training data. We keep client sentences that clearly match ONE category by keyword and
write them to data/seeds/corpus_weak.jsonl with source="corpus_weak".

Use them for: extra English variety (opt-in during training with --use-weak), testing
embeddings on realistic text, and seeds for the optional LLM paraphraser. State in the report
that these labels are weak.
"""
from __future__ import annotations

import argparse
import re

import pandas as pd

from common.io import write_jsonl
from common.paths import CORPUS, SEEDS
from common.pii import mask

RULES = {
    ("Network", "call_drops_poor_coverage"): r"\b(no (signal|coverage|service)|coverage|dropp?ed calls?|calls? (keep )?dropping|signal)\b",
    ("Network", "slow_data"): r"\b(slow (data|internet|speeds?)|data speeds? (is|are) slow|internet is slow)\b",
    ("Billing", "dispute_charge"): r"\b(overcharg\w*|charged (twice|extra|for)|wrong charge|bill (is|was) (too )?high|unexpected charges?|late fee)\b",
    ("Recharge", "upi_recharge_not_reflected"): r"\b(payment (didn'?t|did not) go through|paid but|top.?up)\b",
    ("Activation", "esim_activation_pending"): r"\b(activat\w+ (my|the|a) (new )?(sim|phone|line)|new sim|esim|port(ing)? (my )?number)\b",
    ("Other", "cancel_service"): r"\b(cancel (my|the) (mobile )?(service|account|line|plan)|switch(ing)? to another (carrier|provider))\b",
}
COMPILED = {k: re.compile(v, re.I) for k, v in RULES.items()}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--max-per-label", type=int, default=150)
    a = ap.parse_args()
    if not CORPUS.exists():
        print(f"Corpus not found at {CORPUS}. Put telecom_corpus_supplimental.csv in data/raw/ first.")
        return
    df = pd.read_csv(CORPUS, usecols=["conversation_id", "speaker", "text"])
    client = df[(df.speaker == "client") & df.text.notna()].copy()
    # Drop greetings that name the agent ("Hi Lelia, ...") - a name and a near-duplicate source.
    client["text"] = client.text.str.replace(r"^(?:[Hh]i|[Hh]ello|[Yy]es|[Yy]eah|[Oo]kay)[ ,.]+(?:[A-Z][a-z]+[,.]?\s*)?", "", regex=True).str.strip()
    client = client[client.text.str.split().str.len().between(8, 45)]

    picked, seen = [], set()
    counts = {k: 0 for k in RULES}
    for row in client.itertuples():
        hits = [k for k, rx in COMPILED.items() if rx.search(row.text)]
        if len(hits) != 1:                       # skip unmatched and ambiguous matches
            continue
        k = hits[0]
        key = row.text.lower()[:80]
        if counts[k] >= a.max_per_label or key in seen:
            continue
        seen.add(key)
        counts[k] += 1
        picked.append({
            "complaint_id": f"C-CORP-{len(picked) + 1:04d}", "text": mask(row.text), "category": k[0], "intent": k[1],
            "urgency": "Normal", "language": "English", "service": "Mobile", "location": None, "operator": None,
            "timestamp": None, "channel": "Call", "incident_group": None, "is_ambiguous": False,
            "source": "corpus_weak", "conversation_id": row.conversation_id,
        })
    write_jsonl(SEEDS / "corpus_weak.jsonl", picked)
    print(f"Mined {len(picked)} weakly labelled client sentences -> {SEEDS / 'corpus_weak.jsonl'}")
    print({f"{c}/{i}": n for (c, i), n in counts.items()})


if __name__ == "__main__":
    main()
