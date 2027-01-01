# Benchmark Report

Measured on 50 synthetic records and 20 fixed questions.
Retrieval metrics use only evidence-bearing questions with eligible gold records; deleted/off-record-only and unanswerable questions are excluded from Recall@K and MRR.

| Backend | Recall@1 | Recall@3 | Recall@5 | MRR | Abstention Accuracy |
|---|---:|---:|---:|---:|---:|
| Dense-only LSA | 0.6250 | 0.8750 | 1.0000 | 0.7781 | 1.0000 |
| Hybrid BM25 + dense LSA + metadata (RRF) | 0.6250 | 0.9375 | 1.0000 | 0.7656 | 1.0000 |

## Denominators

- Retrieval questions: 16
- Abstention questions: 7
- Restricted and unanswerable gold IDs are not counted as retrieval misses.

## Category results

### Dense-only LSA

| Category | Count | MRR | Recall@5 |
|---|---:|---:|---:|
| attribution | 2 | 0.6000 | 1.0000 |
| change_over_time | 1 | 0.5000 | 1.0000 |
| contradictory | 1 | 1.0000 | 1.0000 |
| false_premise | 2 | 1.0000 | 1.0000 |
| historical | 3 | 0.8333 | 1.0000 |
| sarcasm_hypothetical | 1 | 1.0000 | 1.0000 |
| temporal | 3 | 0.4167 | 1.0000 |
| temporary_exception | 2 | 1.0000 | 1.0000 |
| time_scoped | 1 | 1.0000 | 1.0000 |

### Hybrid RRF

| Category | Count | MRR | Recall@5 |
|---|---:|---:|---:|
| attribution | 2 | 1.0000 | 1.0000 |
| change_over_time | 1 | 0.3333 | 1.0000 |
| contradictory | 1 | 1.0000 | 1.0000 |
| false_premise | 2 | 1.0000 | 1.0000 |
| historical | 3 | 1.0000 | 1.0000 |
| sarcasm_hypothetical | 1 | 0.3333 | 1.0000 |
| temporal | 3 | 0.3611 | 1.0000 |
| temporary_exception | 2 | 0.7500 | 1.0000 |
| time_scoped | 1 | 1.0000 | 1.0000 |

## Limitations

The dense baseline is a deterministic corpus-fitted TF-IDF + truncated-SVD LSA encoder. It is a true dense latent-semantic representation but is not a pretrained neural sentence encoder. The hybrid pipeline adds BM25 and metadata ranking. Results are limited to the small fixed synthetic corpus and are not production performance claims.
