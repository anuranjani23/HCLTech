"""Decision thresholds (design doc section 3). Shared by evaluation and the backend, so the
numbers in the report are the numbers the system actually uses. Tune here, justify in the report."""

LOW_CONFIDENCE = 0.60        # category confidence below this -> clarify / human
AMBIGUITY_GAP = 0.15         # top-2 category probabilities closer than this -> ambiguous
DISAGREEMENT_CAP = 0.55      # supervised and zero-shot disagree -> cap confidence, needs human
AUTO_SEND_THRESHOLD = 0.85   # three-tier routing: >= this and nothing risky -> auto-send (if enabled)

TOP_K = 5                    # linking candidates
LINK_WINDOW_HOURS = 24       # linking pre-filter
EVIDENCE_TOP_K = 3

# Fallback linking / evidence thresholds per embedder. modelling/tune_linking.py overwrites the
# linking ones in modelling/artifacts/linking_thresholds.json from labelled pairs.
DEFAULT_THRESHOLDS = {
    "tfidf": {"t_high": 0.60, "t_low": 0.40, "evidence_cutoff": 0.15},
    "e5": {"t_high": 0.90, "t_low": 0.84, "evidence_cutoff": 0.80},
}
