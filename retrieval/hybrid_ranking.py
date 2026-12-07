from rank_bm25 import BM25Okapi

from .preprocessing import exact_key


def tokens(text):
    return exact_key(text).split()


class KeywordIndex:
    def __init__(self, records):
        records = sorted(records, key=lambda row: row.id)
        self.ids = [row.id for row in records]
        corpus = [tokens(row.text) for row in records]
        self.index = BM25Okapi(corpus) if any(corpus) else None

    def scores(self, text):
        if not self.index:
            return {}
        return dict(zip(self.ids, map(float, self.index.get_scores(tokens(text)))))


def reciprocal_rank_fusion(rankings, constant):
    scores = {}
    for ranking in rankings:
        for rank, key in enumerate(ranking, start=1):
            scores[key] = scores.get(key, 0.0) + 1 / (constant + rank)
    return scores
