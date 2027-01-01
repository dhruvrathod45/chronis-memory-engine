"""Reproducible retrieval and abstention benchmark for the fixed evaluation suite.

Evaluates two backends on the exact same 50-record synthetic dataset and
20-question evaluation suite:
1. ``dense_only_lsa``: corpus-fitted TF-IDF + truncated-SVD LSA cosine baseline
   (explicitly *not* a pretrained neural sentence encoder).
2. ``hybrid_rrf``: BM25 + dense LSA + metadata ranking fused via RRF (``k=60``).

Metrics reported:
- Recall@1, Recall@3, Recall@5 (over the 16 questions with >=1 eligible gold ID).
- Mean Reciprocal Rank (MRR = average of 1 / rank of first relevant hit).
- Abstention Accuracy (exact status match on ``insufficient_evidence`` and
  ``contradiction`` questions; 7 questions in the fixed suite).
"""
import json
from pathlib import Path
from collections import defaultdict

from memory_engine.engine import MemoryEngine

ROOT = Path(__file__).resolve().parent
DATASET = ROOT / "data" / "dataset.jsonl"
QUESTIONS = ROOT / "data" / "evaluation_questions.jsonl"
OUT_JSON = ROOT / "reports" / "benchmark_results.json"
OUT_MD = ROOT / "reports" / "benchmark_report.md"


def read_jsonl(path: Path) -> list[dict]:
    """Load non-empty JSON Lines objects from ``path``."""
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def metrics(rows: list[dict], engine: MemoryEngine, retrieve) -> dict:
    """Compute Recall@{1,3,5}, MRR, per-category breakdowns, and Abstention Accuracy.

    Important denominator convention:
    - Questions whose expected evidence IDs are empty (unanswerable/injection)
      or exclusively restricted (deleted/off-record) are *excluded* from
      Recall@K and MRR so they are evaluated as abstention cases rather than
      impossible retrieval misses.
    """
    recall_hits = {1: 0, 3: 0, 5: 0}
    reciprocal = 0.0
    retrieval_count = 0
    abstention_correct = abstention_total = 0
    category = defaultdict(lambda: {"count": 0, "rr": 0.0, "retrieved": 0})
    eligible_ids = set(engine.records)

    for row in rows:
        relevant = set(row["expected_evidence_ids"]) & eligible_ids
        if relevant:
            retrieval_count += 1
            retrieved = retrieve(row["query"], 5)
            ids = [record.id for record in retrieved]
            for k in recall_hits:
                if relevant.intersection(ids[:k]):
                    recall_hits[k] += 1
            # First-hit reciprocal rank (1-indexed); 0.0 if absent from top-5.
            rank = next((i for i, record_id in enumerate(ids, 1) if record_id in relevant), None)
            reciprocal += 0.0 if rank is None else 1.0 / rank
            cat = category[row["category"]]
            cat["count"] += 1
            cat["rr"] += 0.0 if rank is None else 1.0 / rank
            cat["retrieved"] += int(rank is not None)

        expected_status = row["expected_status"]
        if expected_status in {"insufficient_evidence", "contradiction"}:
            abstention_total += 1
            actual = engine.query(row["query"]).status
            abstention_correct += int(actual == expected_status)

    return {
        "retrieval_question_count": retrieval_count,
        "abstention_question_count": abstention_total,
        "recall_at_1": recall_hits[1] / max(1, retrieval_count),
        "recall_at_3": recall_hits[3] / max(1, retrieval_count),
        "recall_at_5": recall_hits[5] / max(1, retrieval_count),
        "mrr": reciprocal / max(1, retrieval_count),
        "abstention_accuracy": abstention_correct / max(1, abstention_total),
        "by_category": {
            name: {
                "count": values["count"],
                "mrr": values["rr"] / max(1, values["count"]),
                "recall_at_5": values["retrieved"] / max(1, values["count"]),
            }
            for name, values in sorted(category.items())
        },
    }


def main() -> None:
    """Run both backends, persist JSON and Markdown reports, and print JSON results."""
    # Disable tombstone persistence so benchmarking never leaves runtime sidecars.
    engine = MemoryEngine(DATASET, persist_tombstones=False)
    rows = read_jsonl(QUESTIONS)
    results = {
        "dense_only_lsa": metrics(rows, engine, lambda query, k: engine.retrieve_dense_only(query, k)),
        "hybrid_rrf": metrics(rows, engine, lambda query, k: engine.retrieve(query, k)),
        "settings": {
            # Use POSIX separators so generated JSON stays identical across OSes.
            "dataset": DATASET.relative_to(ROOT).as_posix(),
            "questions": QUESTIONS.relative_to(ROOT).as_posix(),
            "question_count": len(rows),
            "rrf_k": 60,
            "dense_backend": "corpus-fitted TF-IDF + truncated-SVD latent semantic dense embeddings; not pretrained",
            "lexical_backend": "BM25",
            "metadata_backend": "speaker/subject/session/timestamp metadata ranking and optional hard filters",
            "abstention_treatment": "Exact status match on insufficient_evidence and contradiction evaluation cases.",
            "retrieval_denominator": "Only questions with at least one eligible gold evidence ID; deleted/off-record-only and unanswerable questions are excluded.",
        },
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

    # Format to 4 decimals everywhere so Markdown and README stay numerically consistent.
    def table(label: str, values: dict) -> str:
        return (
            f"| {label} | {values['recall_at_1']:.4f} | {values['recall_at_3']:.4f} | "
            f"{values['recall_at_5']:.4f} | {values['mrr']:.4f} | "
            f"{values['abstention_accuracy']:.4f} |"
        )

    report = [
        "# Benchmark Report", "",
        f"Measured on {len(read_jsonl(DATASET))} synthetic records and {len(rows)} fixed questions.",
        "Retrieval metrics use only evidence-bearing questions with eligible gold records; deleted/off-record-only and unanswerable questions are excluded from Recall@K and MRR.",
        "", "| Backend | Recall@1 | Recall@3 | Recall@5 | MRR | Abstention Accuracy |",
        "|---|---:|---:|---:|---:|---:|",
        table("Dense-only LSA", results["dense_only_lsa"]),
        table("Hybrid BM25 + dense LSA + metadata (RRF)", results["hybrid_rrf"]), "",
        "## Denominators", "",
        f"- Retrieval questions: {results['hybrid_rrf']['retrieval_question_count']}",
        f"- Abstention questions: {results['hybrid_rrf']['abstention_question_count']}",
        "- Restricted and unanswerable gold IDs are not counted as retrieval misses.",
        "", "## Category results", "", "### Dense-only LSA", "",
        "| Category | Count | MRR | Recall@5 |", "|---|---:|---:|---:|",
    ]
    for name, value in results["dense_only_lsa"]["by_category"].items():
        report.append(f"| {name} | {value['count']} | {value['mrr']:.4f} | {value['recall_at_5']:.4f} |")
    report.extend(["", "### Hybrid RRF", "", "| Category | Count | MRR | Recall@5 |", "|---|---:|---:|---:|"])
    for name, value in results["hybrid_rrf"]["by_category"].items():
        report.append(f"| {name} | {value['count']} | {value['mrr']:.4f} | {value['recall_at_5']:.4f} |")
    report.extend([
        "", "## Limitations", "",
        "The dense baseline is a deterministic corpus-fitted TF-IDF + truncated-SVD LSA encoder. It is a true dense latent-semantic representation but is not a pretrained neural sentence encoder. The hybrid pipeline adds BM25 and metadata ranking. Results are limited to the small fixed synthetic corpus and are not production performance claims.",
    ])
    OUT_MD.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
