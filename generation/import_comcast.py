"""OPTIONAL: import the Kaggle Comcast complaints CSV as weakly labelled extra English text.

    python -m generation.import_comcast

Download Comcast_telecom_complaints_data.csv from Kaggle ("telecom-complaints-monitoring-system",
the dataset used in comcast-telecom-complaints.ipynb) into data/raw/. Its "Customer Complaint"
column is a short title ("Comcast Data Caps", "Unfair Billing Practices"). We map titles to our
categories with keywords (the same idea as the notebook's internet / billing / service groups),
drop titles that match nothing or several categories, and write data/seeds/comcast_weak.jsonl.
"""
from __future__ import annotations

import re

import pandas as pd

from common.io import write_jsonl
from common.paths import COMCAST, SEEDS
from common.pii import mask

RULES = {
    ("Network", "slow_data"): r"\b(speed|slow|throttl\w*|outage|internet (not|down|issue)|connection|disconnect\w*|no service|intermittent)\b",
    ("Billing", "dispute_charge"): r"\b(bill\w*|charg\w*|overcharg\w*|fee|price|pricing|data cap\w*|refund)\b",
    ("Activation", "fiber_activation_pending"): r"\b(install\w*|activation|activate|setup)\b",
    ("Other", "cancel_service"): r"\b(cancel\w*|contract|customer service|rude|harass\w*|fraud\w*)\b",
}


def main() -> None:
    if not COMCAST.exists():
        print(f"Not found: {COMCAST}. Download the Kaggle CSV into data/raw/ to use this optional step.")
        return
    df = pd.read_csv(COMCAST)
    out = []
    for i, row in enumerate(df.itertuples()):
        title = str(getattr(row, "_2", "") or row[2])
        hits = [k for k, rx in RULES.items() if re.search(rx, title, re.I)]
        if len(hits) != 1 or len(title.split()) < 3:
            continue
        out.append({"complaint_id": f"C-CMC-{i:05d}", "text": mask(title), "category": hits[0][0], "intent": hits[0][1],
                    "urgency": "Normal", "language": "English", "service": "Broadband", "location": None, "operator": None,
                    "timestamp": None, "channel": "Call", "incident_group": None, "is_ambiguous": False, "source": "comcast_weak"})
    write_jsonl(SEEDS / "comcast_weak.jsonl", out)
    print(f"Imported {len(out)} weakly labelled Comcast titles -> {SEEDS / 'comcast_weak.jsonl'}")


if __name__ == "__main__":
    main()
