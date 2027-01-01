# Benchmark Report

Measured on 50 synthetic records and 20 fixed questions.
Retrieval metrics use only evidence-bearing questions with eligible gold records; deleted/off-record-only and unanswerable questions are excluded from Recall@K and MRR.

| Backend | Recall@1 | Recall@3 | Recall@5 | MRR | Abstention Accuracy |
|---|---:|---:|---:|---:|---:|
| Dense-only LSA | 0.625 | 0.875 | 1.000 | 0.778 | 1.000 |
| Hybrid BM25 + cosine + metadata (RRF) | 0.625 | 0.938 | 1.000 | 0.766 | 1.000 |

## Denominators

- Retrieval questions: 16
- Abstention questions: 7
- Restricted and unanswerable gold IDs are not counted as retrieval misses.

## Category results

### Dense-only LSA

| Category | Count | MRR | Recall@5 |
|---|---:|---:|---:|
| attribution | 2 | 0.600 | 1.000 |
| change_over_time | 1 | 0.500 | 1.000 |
| contradictory | 1 | 1.000 | 1.000 |
| false_premise | 2 | 1.000 | 1.000 |
| historical | 3 | 0.833 | 1.000 |
| sarcasm_hypothetical | 1 | 1.000 | 1.000 |
| temporal | 3 | 0.417 | 1.000 |
| temporary_exception | 2 | 1.000 | 1.000 |
| time_scoped | 1 | 1.000 | 1.000 |

### Hybrid

| Category | Count | MRR | Recall@5 |
|---|---:|---:|---:|
| attribution | 2 | 1.000 | 1.000 |
| change_over_time | 1 | 0.333 | 1.000 |
| contradictory | 1 | 1.000 | 1.000 |
| false_premise | 2 | 1.000 | 1.000 |
| historical | 3 | 1.000 | 1.000 |
| sarcasm_hypothetical | 1 | 0.333 | 1.000 |
| temporal | 3 | 0.361 | 1.000 |
| temporary_exception | 2 | 0.750 | 1.000 |
| time_scoped | 1 | 1.000 | 1.000 |

## Limitations

The dense baseline is a deterministic corpus-fitted TF-IDF + truncated-SVD LSA encoder. It is a true dense latent-semantic representation but is not a pretrained neural sentence encoder. The hybrid pipeline adds BM25 and metadata ranking. Results are limited to the small fixed synthetic corpus.
Results are on a small fixed synthetic corpus and are not production performance claims.
