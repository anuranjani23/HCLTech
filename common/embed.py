"""One embedding interface for duplicate linking and evidence retrieval.

  * "e5"    intfloat/multilingual-e5-base via sentence-transformers (needs the package + model download).
            Adds the required "query: " / "passage: " prefixes.
  * "tfidf" character n-gram TF-IDF fitted on the training texts. No download, works offline,
            handles Hindi / Hinglish spelling variation reasonably. Always available as the fallback.

Vectors are L2-normalized, so cosine similarity is a dot product. Thresholds differ a lot between
embedders (e5 scores bunch up between 0.7 and 1.0), so modelling/tune_linking.py tunes them per embedder.
"""
from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from common.text import normalize

E5_MODEL = "intfloat/multilingual-e5-base"


class Embedder:
    def __init__(self, name: str = "tfidf"):
        self.name = name
        self._model = None
        self._vec: TfidfVectorizer | None = None

    # ---------------- tfidf
    def fit(self, texts: list[str]) -> "Embedder":
        if self.name == "tfidf":
            self._vec = TfidfVectorizer(preprocessor=normalize, analyzer="char_wb", ngram_range=(2, 4),
                                        min_df=1, sublinear_tf=True).fit(texts)
        return self

    def save(self, path: Path) -> None:
        joblib.dump({"name": self.name, "vec": self._vec}, path)

    @classmethod
    def load(cls, path: Path) -> "Embedder":
        d = joblib.load(path)
        e = cls(d["name"])
        e._vec = d["vec"]
        return e

    # ---------------- encode
    def _e5(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer   # optional dependency
            self._model = SentenceTransformer(E5_MODEL)
        return self._model

    def encode(self, texts: list[str], kind: str = "query") -> np.ndarray:
        if self.name == "e5":
            prefixed = [f"{kind}: {t}" for t in texts]
            return np.asarray(self._e5().encode(prefixed, normalize_embeddings=True, batch_size=32))
        if self._vec is None:
            raise RuntimeError("TF-IDF embedder is not fitted; call fit() or load()")
        m = self._vec.transform(texts).astype(np.float32).toarray()
        n = np.linalg.norm(m, axis=1, keepdims=True)
        return m / np.where(n == 0, 1, n)


def available(name: str) -> bool:
    if name == "tfidf":
        return True
    try:
        import sentence_transformers  # noqa: F401
        return True
    except ImportError:
        return False
