# Duplicate linking (tfidf)

t_high = 0.68 (link, no LLM), t_low = 0.05 (borderline band -> LLM verifier), tuned on 119 train pairs for >= 0.95 precision.

| Set | Pairs (pos) | P/R no filter @t_high | P/R with filter @t_high | P/R with filter @t_low | Hard negatives falsely linked (no filter -> filter) | P@k / R@k with filter | P@k / R@k no filter |
|---|---|---|---|---|---|---|---|
| train | 570 (114) | 0.235 / 0.035 | 1.0 / 0.035 | 0.944 / 0.746 | 13 -> 0 of 342 | 0.917 / 0.852 | 0.093 / 0.081 |
| test | 264 (53) | 0.4 / 0.075 | 1.0 / 0.075 | 1.0 / 0.981 | 6 -> 0 of 158 | 1.0 / 0.777 | 0.262 / 0.223 |
| seed_test | 41 (15) | 0.0 / 0.0 | None / 0.0 | 1.0 / 0.533 | 1 -> 0 of 11 | 1.0 / 1.0 | 0.242 / 0.258 |
