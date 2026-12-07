"""The retrieval tests need the RAG dependencies (chromadb, rank-bm25; sentence-transformers for the
real model). Skip them cleanly when those aren't installed, so `pytest` still runs everything else."""
import importlib.util
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

collect_ignore = []
if not all(importlib.util.find_spec(m) for m in ("chromadb", "rank_bm25")):
    collect_ignore.append("test_retrieval.py")
