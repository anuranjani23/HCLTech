"""Frozen train/test split.

  * B01 (written separately from the generator) -> "seed_test": an honest held-out set whose wording
    the generator never saw. Report metrics on it separately; it is the closest thing to real data.
  * generated rows -> "train" / "test", stratified by category, with every incident group kept
    entirely on one side (otherwise linking metrics leak).
  * weak rows (corpus / Comcast) -> "train" only, and only if requested.
"""
from __future__ import annotations

import random
from collections import defaultdict


def assign(rows: list[dict], test_share: float, seed: int) -> None:
    rng = random.Random(seed)
    gen = [r for r in rows if r["origin"] == "generated"]

    # Incident groups move as one unit; pick ~test_share of groups for test.
    groups = sorted({r["incident_group"] for r in gen if r["incident_group"]})
    rng.shuffle(groups)
    test_groups = set(groups[: round(len(groups) * test_share)])

    by_cat = defaultdict(list)
    for r in gen:
        if r["incident_group"]:
            r["split"] = "test" if r["incident_group"] in test_groups else "train"
        else:
            by_cat[r["category"]].append(r)
    for cat_rows in by_cat.values():
        cat_rows.sort(key=lambda r: r["complaint_id"])
        rng.shuffle(cat_rows)
        k = round(len(cat_rows) * test_share)
        for i, r in enumerate(cat_rows):
            r["split"] = "test" if i < k else "train"

    for r in rows:
        if r["origin"] == "b01":
            r["split"] = "seed_test"
        elif r["origin"] == "weak":
            r["split"] = "train"
