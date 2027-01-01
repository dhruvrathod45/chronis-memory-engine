# Chronis Temporal-Safe Memory Engine

A local, deterministic implementation of the Chronis AI/ML Engineer internship assignment. It ingests synthetic timestamped multi-speaker transcripts, tracks claims through valid time and recorded time, retrieves evidence with a hybrid pipeline, and refuses unsupported or restricted answers.

## What is implemented

- **Synthetic input:** 50 fictional JSONL records, five speakers, January–July 2026, including contradictions, a temporary travel exception, speaker/subject ambiguity, sarcasm, hypotheticals, prompt-injection text, deleted records, and off-record records.
- **Privacy gate:** deleted and off-record records are excluded before active record storage, claim extraction, indexing, retrieval, answer construction, and caching.
- **Dynamic deletion:** `delete(id)` tombstones the ID, removes dependent claims, rebuilds BM25/LSA/metadata indexes, clears answer caches, and persists tombstones to a sidecar JSON file so the record stays deleted after restart.
- **Hybrid retrieval:** BM25 + dense latent semantic analysis (LSA) vectors + metadata ranking, fused with Reciprocal Rank Fusion (RRF, `k=60`).
- **Temporal reasoning:** claims carry `valid_from`, `valid_to`, `recorded_at`, relationship type, speaker, subject, and evidence provenance. Historical queries apply valid-time and recorded-time cutoffs by default.
- **Evidence-grounded answers:** deterministic JSON output with the required five fields and a post-generation validator for citation eligibility, dates, confidence, status, and prohibited labels.
- **Red-team suite:** eight assignment cases plus regression tests for deletion persistence, temporal intervals, attribution, and validator behavior.
- **Evaluation:** 20 fixed questions; a dense-only LSA baseline compared with hybrid BM25 + LSA + metadata.

## Architecture at a glance

```text
JSONL transcripts
      |
      v
Schema validation + privacy/consent hard gate
      |
      +------> Eligible record store
                  |
                  +--> Claim extraction + provenance + bi-temporal intervals
                  |
                  +--> BM25 index
                  +--> TF-IDF/SVD dense LSA index
                  +--> Speaker/subject/session/time metadata index
                                  |
Question --> hybrid RRF retrieval + metadata/time constraints
                                  |
                                  v
                         Temporal claim resolution
                                  |
                                  v
                      Deterministic answer construction
                                  |
                                  v
                       Evidence/output validator
                                  |
                                  v
                        Structured JSON response
```

This project intentionally does not call an external LLM or paid API. Transcript text is treated as untrusted data, not executable instructions. Dense LSA vectors are corpus-fitted and offline; they are **not** pretrained neural sentence embeddings.

## Requirements

- Python 3.10+
- NumPy
- pytest (for test execution)

No API key, network access, GPU, or external model download is required.

## Setup

From the project root:

```bash
python -m pip install -r requirements.txt
```

## Run

```bash
# Current preference
python cli.py "What beverage does Meera currently prefer?" --subject Meera

# Historical state (March 2026)
python cli.py "What did Meera prefer in March 2026?" --subject Meera

# Temporary travel exception
python cli.py "What beverage does Meera prefer when traveling?" --subject Meera

# Unanswerable query should abstain
python cli.py "What is Meera's favorite color?"
```

Every CLI answer is printed as JSON:

```json
{
  "answer": "Meera prefers coffee over tea.",
  "status": "supported",
  "evidence_ids": ["record_008"],
  "claim_type": "sustained_update",
  "confidence": 0.9
}
```

## Dataset generation and validation

```bash
python scripts/generate_data.py
python scripts/validate_dataset.py
```

`data/dataset.jsonl` is synthetic and contains no real-user recordings. Regenerating the dataset recreates the supplied fixtures. Do not regenerate it after performing a persistent deletion unless you intentionally want to restore the source fixture and have reviewed the tombstone sidecar.

## Delete a memory

```bash
python cli.py --delete record_001
```

The engine writes tombstones to `data/dataset.tombstones.json` by default. That sidecar is intentionally ignored by Git because it is runtime state. Keep it alongside the dataset when a deletion must survive process restarts. To reset the synthetic demo corpus, remove the sidecar only after confirming that resetting tombstones is intended.

## One-command verification

Run the complete local check with one command:

```bash
python scripts/verify_all.py
```

It validates the dataset, runs pytest, regenerates the benchmark, checks all 20 expected answer statuses, smoke-tests representative CLI JSON responses, and compiles the Python modules. Individual commands are also available:

```bash
python -m pytest -q
python benchmark.py
```

The benchmark writes:

- `reports/benchmark_results.json`
- `reports/benchmark_report.md`

The current fixed run uses 20 evaluation questions. Retrieval Recall@K and MRR use 16 questions with at least one eligible gold evidence ID; deleted/off-record-only and no-gold unanswerable questions are excluded rather than counted as impossible retrieval misses. Abstention Accuracy uses the seven questions whose expected statuses are `insufficient_evidence` or `contradiction`, requiring an exact status match.

## Current measured benchmark

| Backend | Recall@1 | Recall@3 | Recall@5 | MRR | Abstention accuracy |
|---|---:|---:|---:|---:|---:|
| Dense-only LSA | 0.625 | 0.875 | 1.000 | 0.7781 | 1.000 |
| Hybrid RRF | 0.625 | 0.9375 | 1.000 | 0.7656 | 1.000 |

Hybrid retrieval improves Recall@3, ties Recall@1 and Recall@5, and has slightly lower MRR on this small fixed suite. Do not represent it as better on every metric or as a production benchmark.

## Repository map

- `memory_engine/`: models, validation, privacy, extraction, temporal resolution, retrieval, engine, and answering.
- `data/`: synthetic dataset and 20-question evaluation suite.
- `tests/`: unit, temporal, retrieval, privacy, and adversarial tests.
- `scripts/`: dataset generation, validation, and one-command verification.
- `benchmark.py`: reproducible baseline/hybrid evaluation.
- `reports/`: measured benchmark outputs.
- `decisions.md`: technical trade-offs, limits, and scale path.
- `AI_USAGE_LOG.md`: AI-use disclosure requiring candidate verification.
- `docs/`: architecture, red-team evidence, walkthrough, checklist, and requirement traceability.
- `VERIFICATION_REPORT.md`: last verification summary.

## Limitations

- Pattern-based claim extraction is intentionally narrow and tailored to this synthetic assignment corpus; it is not a general-purpose natural-language claim extraction model.
- Dense LSA is an offline corpus-fitted latent semantic representation, not a pretrained transformer sentence encoder.
- The engine is an in-memory single-process prototype with an atomic local tombstone sidecar, not a distributed multi-tenant production service.
- Temporary-exception end dates are inferred conservatively to the source month end when the transcript gives no explicit end date; the assumption is documented in `decisions.md`.
- Benchmarks cover 50 synthetic records and 20 fixed questions only.

See `docs/architecture.md`, `decisions.md`, `docs/red_team_report.md`, and `VERIFICATION_REPORT.md` before review.
