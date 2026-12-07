"""TF-IDF + logistic regression pipelines.

Word 1-2 grams catch phrases ("not working", "paisa kat gaya"); character 2-5 grams make the model
robust to typos and to the many spellings of romanized Hindi. class_weight="balanced" stops Network
(the largest class) from swallowing the small ones.

Pipelines reference common.text.normalize by import path, so the backend can unpickle them as long
as the repo root is on the Python path.
"""
from __future__ import annotations

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

from common.text import normalize


def make_pipeline(C: float = 4.0, seed: int = 42) -> Pipeline:
    features = FeatureUnion([
        ("word", TfidfVectorizer(preprocessor=normalize, ngram_range=(1, 2), min_df=1, sublinear_tf=True)),
        ("char", TfidfVectorizer(preprocessor=normalize, analyzer="char_wb", ngram_range=(2, 5), min_df=2,
                                 sublinear_tf=True, max_features=40000)),
    ])
    return Pipeline([("features", features),
                     ("clf", LogisticRegression(C=C, max_iter=3000, class_weight="balanced", random_state=seed))])


def top_terms(pipe: Pipeline, text: str, label: str, k: int = 5) -> list[str]:
    """Word features that pushed `text` towards `label` (shown to the agent as 'why this label')."""
    feats = pipe.named_steps["features"]
    clf = pipe.named_steps["clf"]
    x = feats.transform([text])
    names = feats.get_feature_names_out()
    classes = list(clf.classes_)
    if label not in classes:
        return []
    row = clf.coef_[classes.index(label)] if clf.coef_.shape[0] > 1 else clf.coef_[0] * (1 if classes.index(label) == 1 else -1)
    contrib = x.multiply(row).toarray()[0]
    order = [i for i in contrib.argsort()[::-1] if contrib[i] > 0 and names[i].startswith("word__")]
    return [names[i].removeprefix("word__") for i in order[:k]]
