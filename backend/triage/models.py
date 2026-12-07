"""Load each model once, lazily. A model that fails to load returns None and its stage falls back."""
from __future__ import annotations

import logging
from functools import lru_cache

import joblib

from backend.triage import config
from common.embed import Embedder, available

log = logging.getLogger(__name__)


@lru_cache(maxsize=None)
def classifier() -> dict | None:
    try:
        return joblib.load(config.CLASSIFIER_PATH)
    except Exception as e:  # noqa: BLE001
        log.warning("classifier not loaded (%s). Run: python -m modelling.train", e)
        return None


@lru_cache(maxsize=None)
def embedder() -> Embedder | None:
    try:
        if config.EMBEDDER == "e5":
            return Embedder("e5") if available("e5") else None
        return Embedder.load(config.EMBEDDER_PATH)
    except Exception as e:  # noqa: BLE001
        log.warning("embedder not loaded (%s). Run: python -m modelling.tune_linking", e)
        return None


@lru_cache(maxsize=None)
def zeroshot(name: str):
    if not config.USE_ZEROSHOT:
        return None
    try:
        from transformers import pipeline   # optional dependency
        return pipeline("zero-shot-classification", model=name)
    except Exception as e:  # noqa: BLE001
        log.warning("zero-shot model %s not loaded (%s)", name, e)
        return None
