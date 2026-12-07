"""Expand the synthetic complaint set.

    python -m generation.generate_synthetic --batch G01 --seed 7

Writes data/generated/synthetic_<batch>.jsonl in the same schema as B01, with the raw
(unmasked) text in "text": preprocessing masks it, exactly as it would for real data.

What it generates, and why:
  * incident clusters   3-5 complaints about one outage (same operator, service, city, area, ~1 h window)
                        -> positives for duplicate linking (FR-03, T-02)
  * look-alikes         same symptom but a different operator, city or day, incident_group = null
                        -> hard negatives (T-04: shared keyword, different incident)
  * single complaints   every intent, balanced by category, in English, Hinglish and Hindi
  * ambiguous           too little information to act on (T-03)
  * noise               typos, casing, fillers, and PII (phones, emails, account IDs, names) for T-07
"""
from __future__ import annotations

import argparse
import math
import random
from datetime import datetime, timedelta, timezone

from common.io import write_jsonl
from common.labels import CHANNELS, INTENTS, OUTAGE_INTENTS, UNCLEAR
from common.paths import GENERATED
from common.text import exact_key
from generation.templates import (AMBIGUOUS, APPS, AREAS, OP_DISPLAY, OPERATORS_FOR_SERVICE, PLANS,
                                  SERVICE_FOR_INTENT, SLOTS, T, VAS)

IST = timezone(timedelta(hours=5, minutes=30))
LANG_WEIGHTS = {"English": 0.42, "Hinglish": 0.38, "Hindi": 0.20}
FIRST = ["Rahul", "Priya", "Amit", "Sneha", "Vikram", "Anjali", "Karthik", "Fatima", "Arjun", "Neha", "Suresh", "Divya"]
LAST = ["Sharma", "Iyer", "Khan", "Reddy", "Gupta", "Nair", "Das", "Patel", "Singh", "Menon"]


class Gen:
    def __init__(self, batch: str, seed: int, start: datetime, days: int):
        self.r = random.Random(seed)
        self.batch = batch
        self.start, self.days = start, days
        self.n = 0
        self.rows: list[dict] = []
        self.seen: set[str] = set()

    # ------------------------------------------------------------------ helpers
    def lang(self) -> str:
        return self.r.choices(list(LANG_WEIGHTS), weights=list(LANG_WEIGHTS.values()))[0]

    def ts(self, base: datetime | None = None, jitter_min: tuple[int, int] = (0, 0)) -> datetime:
        if base is None:
            base = self.start + timedelta(days=self.r.randrange(self.days), minutes=self.r.randrange(7 * 60, 23 * 60))
        return base + timedelta(minutes=self.r.randint(*jitter_min))

    def fill(self, template: str, lang: str, op: str, service: str, city: str, area: str, crowd: bool, urgent: bool) -> str:
        s = SLOTS[lang]
        text = template.format(
            op=OP_DISPLAY.get((op, service), op), area=area, city=city, since=self.r.choice(s["since"]),
            crowd=self.r.choice(s["crowd"]) if crowd else "", amt=self.r.choice(["299", "449", "719", "1180", "1499", "2160"]),
            plan=self.r.choice(PLANS[op]), days=self.r.choice(["2", "3", "4", "5", "6"]), app=self.r.choice(APPS),
            vas=self.r.choice(VAS),
        ).strip()
        if urgent:
            text += (". " if not text.endswith((".", "!", "?", "।")) else " ") + self.r.choice(s["urgent"])
        return " ".join(text.split())

    def noise(self, text: str, lang: str) -> str:
        r = self.r
        if lang != "Hindi":
            words = text.split()
            for i, w in enumerate(words):                     # light typos, like real chat
                if len(w) > 4 and w.isalpha() and r.random() < 0.04:
                    j = r.randrange(1, len(w) - 1)
                    words[i] = w[:j] + w[j + 1:] if r.random() < 0.5 else w[:j] + w[j + 1] + w[j] + w[j + 2:]
            text = " ".join(words)
            if r.random() < 0.35:
                text = text.lower()
        if r.random() < 0.25:
            text = text.rstrip(".") + r.choice([" pls", " plz help", "!!", "??", " asap", " pls look into it"])
        return text

    def add_pii(self, text: str, lang: str) -> str:
        r = self.r
        phone = f"{r.choice('6789')}{r.randrange(10**8, 10**9)}"
        name = f"{r.choice(FIRST)} {r.choice(LAST)}"
        email = f"{name.split()[0].lower()}.{name.split()[1].lower()}{r.randrange(10, 99)}@example.com"
        acc = f"AC{r.randrange(100000, 999999)}"
        kind = r.choice(["phone", "phone", "email", "account", "name"])
        if kind == "name" and lang == "English":
            return f"Hi, this is {name}. {text}"
        add = {
            "English": {"phone": f" my number is {phone}", "email": f" contact me at {email}", "account": f" account id {acc}", "name": f" my number is {phone}"},
            "Hinglish": {"phone": f" mera number {phone} hai", "email": f" mail kar dena {email}", "account": f" Account {acc}", "name": f" mera number {phone} hai"},
            "Hindi": {"phone": f" मेरा नंबर {phone} है", "email": f" मेरा ईमेल {email} है", "account": f" अकाउंट {acc}", "name": f" मेरा नंबर {phone} है"},
        }[lang][kind]
        return text.rstrip() + ("." if not text.rstrip().endswith((".", "!", "?", "।")) else "") + add

    def emit(self, *, intent, category, urgency, lang, op, service, city, text, when, incident=None,
             ambiguous=False, kind="single") -> bool:
        if self.r.random() < 0.2:
            text = self.add_pii(text, lang)
        key = exact_key(text, service)
        if key in self.seen:
            return False
        self.seen.add(key)
        self.n += 1
        self.rows.append({
            "complaint_id": f"C-{self.batch}-{self.n:04d}", "text": text, "operator": op, "category": category,
            "intent": intent, "urgency": urgency, "language": lang, "service": service, "location": city,
            "timestamp": when.isoformat(timespec="seconds"), "channel": self.r.choice(CHANNELS),
            "incident_group": incident, "is_ambiguous": ambiguous, "source": f"synthetic_{self.batch}", "gen_kind": kind,
        })
        return True

    def complaint(self, intent, *, op=None, city=None, area=None, when=None, crowd=None, incident=None, kind="single",
                  tries=6) -> bool:
        category = next(c for c, lst in INTENTS.items() if intent in lst)
        service = SERVICE_FOR_INTENT.get(intent, "Mobile")
        op = op or self.r.choice(OPERATORS_FOR_SERVICE[service])
        city = city or self.r.choice(list(AREAS))
        area = area or self.r.choice(AREAS[city])
        outage = intent in OUTAGE_INTENTS
        crowd = (self.r.random() < 0.55) if crowd is None else crowd
        urgent = (not outage) and category == "Network" and self.r.random() < 0.15
        urgency = "High" if outage or urgent else "Normal"
        for _ in range(tries):
            lang = self.lang()
            tpl = self.r.choice(T[intent][lang])
            if "{crowd}" not in tpl and crowd and outage:
                tpl += ". {crowd}"
            text = self.noise(self.fill(tpl, lang, op, service, city, area, crowd and outage, urgent), lang)
            if self.emit(intent=intent, category=category, urgency=urgency, lang=lang, op=op, service=service, city=city,
                         text=text, when=when or self.ts(), incident=incident, kind=kind):
                return True
        return False

    # ------------------------------------------------------------------ building blocks
    def incidents(self, n: int) -> None:
        for k in range(1, n + 1):
            intent = self.r.choice(sorted(OUTAGE_INTENTS))
            service = SERVICE_FOR_INTENT.get(intent, "Mobile")
            op = self.r.choice(OPERATORS_FOR_SERVICE[service])
            city = self.r.choice(list(AREAS))
            area = self.r.choice(AREAS[city])
            t0 = self.ts()
            gid = f"INC-{self.batch}-{k:02d}"
            for m in range(self.r.randint(3, 5)):
                self.complaint(intent, op=op, city=city, area=area, when=t0 + timedelta(minutes=m * self.r.randint(4, 15)),
                               crowd=self.r.random() < 0.75, incident=gid, kind="incident")
            # hard negatives: same symptom, but not this incident
            others = [o for o in OPERATORS_FOR_SERVICE[service] if o != op]
            options = ["other_city", "next_day"] + (["other_operator"] if others else [])
            for variant in self.r.sample(options, k=min(len(options), self.r.randint(1, 2))):
                if variant == "other_operator":
                    self.complaint(intent, op=self.r.choice(others), city=city, area=area, when=t0 + timedelta(minutes=self.r.randint(0, 30)), kind="lookalike")
                elif variant == "other_city":
                    c2 = self.r.choice([c for c in AREAS if c != city])
                    self.complaint(intent, op=op, city=c2, when=t0 + timedelta(minutes=self.r.randint(0, 30)), kind="lookalike")
                else:
                    self.complaint(intent, op=op, city=city, area=area, when=t0 + timedelta(days=1, minutes=self.r.randint(0, 120)), kind="lookalike")

    def singles(self, per_category: int, single_outage: int) -> None:
        for category, intents in INTENTS.items():
            pool = [i for i in intents if i not in OUTAGE_INTENTS]
            # Network already gets incident clusters and look-alikes, so it needs fewer singles.
            target = per_category // 2 if category == "Network" else per_category
            for intent in pool:
                for _ in range(math.ceil(target / len(pool))):
                    self.complaint(intent)
            for intent in [i for i in intents if i in OUTAGE_INTENTS]:
                for _ in range(single_outage):
                    self.complaint(intent, crowd=False)

    def ambiguous(self, n: int) -> None:
        made = 0
        for _ in range(n * 4):
            if made >= n:
                break
            lang = self.lang()
            text = self.noise(self.r.choice(AMBIGUOUS[lang]), lang)
            category = self.r.choice(["Network", "Network", "Billing", "Other"])
            op = self.r.choice(["Jio", "Airtel", "Vi", "BSNL"])
            made += self.emit(intent=UNCLEAR, category=category, urgency="Needs review", lang=lang, op=op, service="Mobile",
                              city=self.r.choice(list(AREAS)), text=text, when=self.ts(), ambiguous=True, kind="ambiguous")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--batch", default="G01", help="batch id used in complaint IDs and the file name")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--incidents", type=int, default=24)
    ap.add_argument("--per-category", type=int, default=110, help="single complaints per category (non-outage intents)")
    ap.add_argument("--single-outage", type=int, default=8, help="lone outage complaints per outage intent (no cluster)")
    ap.add_argument("--ambiguous", type=int, default=45)
    ap.add_argument("--start", default="2026-11-20", help="first date of generated timestamps")
    ap.add_argument("--days", type=int, default=17)
    a = ap.parse_args()

    g = Gen(a.batch, a.seed, datetime.fromisoformat(a.start).replace(tzinfo=IST), a.days)
    g.incidents(a.incidents)
    g.singles(a.per_category, a.single_outage)
    g.ambiguous(a.ambiguous)

    out = GENERATED / f"synthetic_{a.batch}.jsonl"
    write_jsonl(out, g.rows)
    from collections import Counter
    print(f"Wrote {len(g.rows)} complaints -> {out}")
    print("by category:", dict(Counter(r["category"] for r in g.rows)))
    print("by kind:    ", dict(Counter(r["gen_kind"] for r in g.rows)))
    print("by language:", dict(Counter(r["language"] for r in g.rows)))


if __name__ == "__main__":
    main()
