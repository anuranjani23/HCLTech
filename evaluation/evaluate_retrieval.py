"""Evaluate retrieval on the manually labelled synthetic query set."""

import argparse
import json
from collections import Counter
from pathlib import Path
from time import perf_counter

import numpy as np

from retrieval.config import ROOT
from retrieval.duplicates import DUPLICATES
from retrieval.evidence_validator import validate_evidence
from retrieval.pipeline import get_pipeline

KINDS = ("faq", "bulletin", "resolved")


def retrieval_metrics(runs, *, k):
    positives = [(pred, expected) for pred, expected in runs if expected]
    retrieved = sum(len(pred) for pred, _ in runs)
    correct = sum(len(set(pred) & expected) for pred, expected in runs)
    return {
        "precision_at_k": correct / (k * len(runs)) if runs else None,
        "returned_precision": correct / retrieved if retrieved else None,
        "recall_at_k": correct / sum(len(expected) for _, expected in positives)
        if positives
        else None,
        "hit_rate_at_k": sum(bool(set(pred) & expected) for pred, expected in positives)
        / len(positives)
        if positives
        else None,
        "mean_reciprocal_rank": sum(
            next((1 / i for i, key in enumerate(pred, 1) if key in expected), 0)
            for pred, expected in positives
        )
        / len(positives)
        if positives
        else None,
        "k": k,
        "retrieved": retrieved,
        "relevant_retrieved": correct,
        "positive_queries": len(positives),
    }


def compare(cases, pipeline, k):
    output = {}
    all_docs = {
        key: doc
        for docs in pipeline.knowledge.documents.values()
        for key, doc in docs.items()
    }
    for baseline in (True, False):
        name = "semantic_only" if baseline else "metadata_and_hybrid"
        duplicate_runs, evidence_runs, details, latencies = [], [], [], []
        invalid, related_correct, related_hits = 0, 0, 0
        expired = Counter()
        for case in cases:
            start = perf_counter()
            query = pipeline._query(case["complaint"])
            vector = pipeline.encoder.encode([query.text_masked], query=True)[0]
            cutoff = min(query.timestamp or query.as_of, query.as_of)
            if baseline:
                matches, _ = pipeline.history.search(
                    query, vector, cutoff, semantic_only=True
                )
                duplicates = [key for key, _ in matches[:k]]
                related = []
                evidence = pipeline.knowledge.search(
                    query, vector, query.as_of, [], k, semantic_only=True
                )
            else:
                matches, _ = pipeline.history.search(query, vector, cutoff)
                duplicates = [
                    item.complaint_id
                    for item in matches
                    if item.match_type in DUPLICATES
                ][:k]
                related = [
                    item.complaint_id
                    for item in matches
                    if item.match_type == "RELATED_INCIDENT"
                ][:k]
                documents, diagnostics, _ = pipeline.knowledge.search(
                    query, vector, query.as_of, matches, k
                )
                evidence = [item.source_id for item in documents]
                expired.update(
                    item["source_id"]
                    for item in diagnostics
                    if item["reason"] == "expired"
                )
            latencies.append((perf_counter() - start) * 1000)
            invalid_ids = []
            for collection, docs in pipeline.knowledge.documents.items():
                selected = [key for key in evidence if key in docs]
                similarity = pipeline.store.scores_for(collection, vector, selected)
                for key in selected:
                    rejected, _ = validate_evidence(
                        docs[key], query, query.as_of, similarity[key], pipeline.config
                    )
                    if rejected:
                        invalid_ids.append(key)
            invalid += len(invalid_ids)
            expected_dups = set(case["expected_duplicate_ids"])
            expected_evidence = set(case["expected_evidence_ids"])
            expected_related = set(case["expected_related_ids"])
            related_hit = bool(set(related) & expected_related)
            related_hits += related_hit
            related_correct += related_hit if expected_related else not related
            duplicate_runs.append((duplicates, expected_dups))
            evidence_runs.append((evidence, expected_evidence))
            details.append(
                {
                    "case_id": case["case_id"],
                    "duplicates": duplicates,
                    "related": related,
                    "evidence": evidence,
                    "invalid_evidence_ids": invalid_ids,
                }
            )
        no_dup = [bool(pred) for pred, expected in duplicate_runs if not expected]
        retrieved = sum(len(pred) for pred, _ in evidence_runs)
        output[name] = {
            "duplicates": retrieval_metrics(duplicate_runs, k=k),
            "duplicate_false_positive_rate": sum(no_dup) / len(no_dup)
            if no_dup
            else None,
            "related_incident_linking_accuracy": related_correct / len(cases),
            "related_positive_hits": related_hits,
            "related_positive_queries": sum(
                bool(case["expected_related_ids"]) for case in cases
            ),
            "knowledge": retrieval_metrics(evidence_runs, k=k),
            "invalid_evidence_rate": invalid / retrieved if retrieved else None,
            "invalid_evidence_count": invalid,
            "evidence_by_source_type": {
                kind: retrieval_metrics(
                    [
                        (
                            [key for key in pred if all_docs[key].type == kind],
                            {key for key in expected if all_docs[key].type == kind},
                        )
                        for pred, expected in evidence_runs
                    ],
                    k=k,
                )
                for kind in KINDS
            },
            "latency_ms": {
                "median": float(np.median(latencies)),
                "p95": float(np.percentile(latencies, 95)),
            },
            "expired_bulletin_rejections_by_source": dict(expired),
            "cases": details,
        }
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--k", type=int, default=3)
    parser.add_argument(
        "--queries", type=Path, default=ROOT / "evaluation" / "test_queries.jsonl"
    )
    parser.add_argument(
        "--output", type=Path, default=ROOT / "evaluation" / "results.json"
    )
    args = parser.parse_args()
    if args.k < 1:
        parser.error("--k must be positive")
    cases = [
        json.loads(line)
        for line in args.queries.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    pipeline = get_pipeline()
    pipeline.encoder.encode(["evaluation warmup"], query=True)
    modes = compare(cases, pipeline, args.k)
    for case in cases:
        if case.get("save_example"):
            result = pipeline.retrieve_context(case["complaint"])
            payload = {"input": case["complaint"], "output": result}
            example = args.output.parent / ("example_" + case["case_id"] + ".json")
            example.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
    result = {
        "k": args.k,
        "dataset": "manually labelled synthetic cases",
        "queries": len(cases),
        "modes": modes,
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {"queries": len(cases), "k": args.k, "results": str(args.output)}, indent=2
        )
    )


if __name__ == "__main__":
    main()
