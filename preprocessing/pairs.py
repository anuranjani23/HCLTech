"""Labelled complaint pairs for tuning and evaluating duplicate linking (FR-03).

label = 1  same incident_group
label = 0  hard negative: same intent and service, but a different operator, city or day (T-04)
label = 0  easy negative: random pair from a different category
Pairs are built inside one split, so thresholds tuned on train pairs are tested on test pairs.
"""
from __future__ import annotations

import itertools
import random
from datetime import datetime


def _hours(a: dict, b: dict) -> float | None:
    if not a["timestamp"] or not b["timestamp"]:
        return None
    return abs((datetime.fromisoformat(a["timestamp"]) - datetime.fromisoformat(b["timestamp"])).total_seconds()) / 3600


def build(rows: list[dict], seed: int, hard_per_pos: int = 3, easy_per_pos: int = 1) -> list[dict]:
    rng = random.Random(seed)
    out = []
    for split_name in sorted({r["split"] for r in rows}):
        part = [r for r in rows if r["split"] == split_name and not r["is_ambiguous"]]
        pos, hard = [], []
        for a, b in itertools.combinations(part, 2):
            if a["incident_group"] and a["incident_group"] == b["incident_group"]:
                pos.append(_pair(a, b, 1, "same_incident"))
            elif a["intent"] == b["intent"] and a["service"] == b["service"] and (a["incident_group"] or b["incident_group"]):
                hard.append(_pair(a, b, 0, "hard_negative"))
        # Keep the hardest negatives: same city and/or operator, close in time.
        hard.sort(key=lambda p: (-(p["same_location"] + p["same_operator"]), p["hours_apart"] if p["hours_apart"] is not None else 1e9))
        n_hard = max(hard_per_pos * len(pos), 10)
        hard = hard[: n_hard // 2] + rng.sample(hard[n_hard // 2:], min(len(hard) - n_hard // 2, n_hard // 2)) if len(hard) > n_hard else hard
        easy = []
        for _ in range(max(easy_per_pos * len(pos), 10) * 3):
            if len(easy) >= max(easy_per_pos * len(pos), 10) or len(part) < 2:
                break
            a, b = rng.sample(part, 2)
            if a["category"] != b["category"]:
                easy.append(_pair(a, b, 0, "easy_negative"))
        out += pos + hard + easy
    return out


def _pair(a, b, label, kind):
    return {"id_a": a["complaint_id"], "id_b": b["complaint_id"], "label": label, "kind": kind,
            "same_operator": a["operator"] == b["operator"], "same_location": a["location"] == b["location"],
            "same_service": a["service"] == b["service"], "hours_apart": _hours(a, b), "split": a["split"]}
