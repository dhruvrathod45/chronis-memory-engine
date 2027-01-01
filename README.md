# Chronis Temporal-Safe Memory Engine

A local, deterministic implementation of the Chronis AI/ML Engineer internship assignment. It ingests synthetic timestamped multi-speaker transcripts, tracks claims through valid time and recorded time, retrieves evidence with a hybrid pipeline, and refuses unsupported or restricted answers.

## What is implemented

- **Synthetic input:** 50 fictional JSONL records, five speakers (`Anita`, `Kabir`, `Meera`, `Nia`, `Ravi`), three subjects (`Kabir`, `Meera`, `Nia`), spanning seven months (January–July 2026), including contradictions, a temporary travel exception, speaker/subject ambiguity, sarcasm, hypotheticals, embedded prompt-injection text, deleted records, and off-record records.
- **Privacy gate:** deleted (`record_024`) and off-record (`record_019`, `record_023`) records are excluded before active record storage, claim extraction, indexing, retrieval, answer construction, and caching (47 eligible active records remain).
- **Dynamic deletion:** `delete(id)` atomically persists a tombstone sidecar JSON file, removes the active record and dependent claims, rebuilds BM25/LSA/metadata indexes, and clears the summary cache so deleted memories stay gone across restarts.
- **Hybrid retrieval:** BM25 + corpus-fitted dense latent semantic analysis (LSA) vectors + structured metadata ranking, fused with Reciprocal Rank Fusion (RRF, `k=60`).
- **Temporal reasoning:** 22 extracted claims carry `valid_from`, `valid_to`, `recorded_at`, relationship type, speaker, subject, and evidence provenance. Historical as-of queries apply inclusive end-of-day UTC valid-time and recorded-time cutoffs by default (`retrospective=True` relaxes only the recorded-time cutoff).
- **Evidence-grounded answers:** deterministic five-field JSON output (`answer`, `status`, `evidence_ids`, `claim_type`, `confidence`) verified by a programmatic post-generation validator checking schema, citation eligibility, dates/years/months, standalone numbers, confidence bounds, prohibited labels, and token grounding.
- **Red-team suite:** all eight required adversarial cases plus regression tests for deletion persistence, bi-temporal end-of-day/timezone boundaries, generalized attribution and exception phrasing, and validator safety checks (39 tests total).
- **Evaluation:** 20 fixed questions comparing a dense-only LSA baseline against hybrid BM25 + LSA + metadata RRF.

## Architecture at a glance

```text
JSONL transcripts
      |
      v
Schema validation + privacy/consent hard gate (+ tombstone load)
      |
      +------> Eligible record store (47 active / 3 excluded)
                  |
                  +--> Claim extraction + provenance + bi-temporal intervals (22 claims)
                  |
                  +--> BM25 lexical index
                  +--> TF-IDF/SVD dense LSA index (not pretrained neural embeddings)
                  +--> Speaker/subject/session/time metadata index
                                  |
Question --> hybrid RRF retrieval (k=60) + hard speaker/subject/time filters
                                  |
                                  v
                         Bi-temporal claim resolution
                                  |
                                  v
                      Deterministic answer construction
                                  |
                                  v
                       Post-generation validator
                                  |
                                  v
                        Structured 5-field JSON
```

This project intentionally does not call an external LLM or paid API. Transcript text is treated as untrusted data, never executable instructions. Dense LSA vectors are corpus-fitted and offline; they are **not** pretrained neural sentence embeddings.

## Requirements

- Python 3.10+ (verified on Python 3.13.15)
- NumPy (`>=1.24`, verified on 2.5.2)
- pytest (`>=8.0`, verified on 9.1.1)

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

# Speaker attribution (who said it vs who it is about)
python cli.py "What is Meera's preference according to Kabir?" --subject Meera

# Leading false premise / contradiction
python cli.py "Why did Kabir quit running in April?" --subject Kabir

# Unanswerable query should abstain
python cli.py "What is Meera's favorite color?"
```

Every CLI answer is printed as structured JSON:

```json
{
  "answer": "Meera prefers coffee over tea.",
  "status": "supported",
  "evidence_ids": [
    "record_008"
  ],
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
# Use a copied dataset when testing so the submission fixture stays clean
python cli.py --data demo-copy.jsonl --delete record_003
```

The engine writes tombstones to `<dataset_stem>.tombstones.json` (`data/dataset.tombstones.json` by default) via temp-file + atomic `os.replace`. That sidecar is intentionally ignored by Git because it is runtime state. Keep it alongside the dataset when a deletion must survive process restarts.

## One-command verification

Run the complete local verification suite with one command:

```bash
python scripts/verify_all.py
```

It validates the dataset, runs all 39 pytest tests, regenerates the benchmark, checks all 20 expected answer statuses, smoke-tests 5 representative CLI JSON responses, and compiles the Python modules under `memory_engine/` and `scripts/`. Individual commands:

```bash
python -m pytest -q
python -m pytest tests/test_adversarial.py -v
python benchmark.py
```

The benchmark writes:

- `reports/benchmark_results.json`
- `reports/benchmark_report.md`

Retrieval Recall@K and MRR use the 16 questions with at least one eligible gold evidence ID; deleted/off-record-only and no-gold unanswerable questions are excluded rather than counted as impossible retrieval misses. Abstention Accuracy uses the 7 questions whose expected statuses are `insufficient_evidence` or `contradiction`, requiring an exact status match.

## Current measured benchmark

| Backend | Recall@1 | Recall@3 | Recall@5 | MRR | Abstention Accuracy |
|---|---:|---:|---:|---:|---:|
| Dense-only LSA | 0.6250 | 0.8750 | 1.0000 | 0.7781 | 1.0000 |
| Hybrid BM25 + dense LSA + metadata (RRF) | 0.6250 | 0.9375 | 1.0000 | 0.7656 | 1.0000 |

Hybrid RRF improves Recall@3 (`0.8750` -> `0.9375`), ties Recall@1 (`0.6250`), Recall@5 (`1.0000`), and Abstention Accuracy (`1.0000`), and improves MRR on `attribution` (`0.6000` -> `1.0000`) and `historical` (`0.8333` -> `1.0000`) queries, while dense-only LSA has slightly higher overall MRR (`0.7781` vs `0.7656`) due to `sarcasm_hypothetical` and `temporal` tie-breaking on this small corpus. Results are strictly for this fixed 50-record synthetic suite and are not production performance claims.

## Repository map

- `memory_engine/`: typed models, schema validation, privacy gate, claim extraction, bi-temporal resolver, BM25/LSA/metadata retrieval + RRF, engine orchestration, and answer builder/validator (with inline technical explanations).
- `data/`: synthetic dataset (50 records) and fixed evaluation suite (20 questions).
- `tests/`: core, temporal/retrieval, and 8-case adversarial test suites (39 tests).
- `scripts/`: dataset generator, dataset validator, and one-command verifier.
- `benchmark.py`: reproducible dense-only LSA vs hybrid RRF evaluation.
- `reports/`: generated JSON and Markdown benchmark reports.
- `decisions.md`: engineering trade-offs, known failure modes, and 50 -> 10M scaling plan.
- `AI_USAGE_LOG.md`: transparent AI-use disclosure.
- `VERIFICATION_REPORT.md`: latest end-to-end verification summary with exact outputs.
- `docs/`: architecture, red-team report, requirements traceability, submission checklist, and walkthrough script.
- `Chronis_Walkthrough_Final.mp4`: finalized technical walkthrough presentation (under 10 minutes).

## Limitations

- Pattern-based claim extraction is intentionally narrow and tailored to this synthetic assignment corpus; it is not a general-purpose natural-language claim extraction model.
- Dense LSA is an offline corpus-fitted latent semantic representation, not a pretrained transformer sentence encoder.
- The engine is an in-memory single-process prototype with an atomic local tombstone sidecar, not a distributed multi-tenant production service.
- Temporary-exception end dates are inferred conservatively to the source month end when the transcript gives no explicit end date; the assumption is documented in `decisions.md`.
- Benchmarks cover 50 synthetic records and 20 fixed questions only.

See [docs/architecture.md](docs/architecture.md), [decisions.md](decisions.md), [docs/red_team_report.md](docs/red_team_report.md), [docs/requirements_traceability.md](docs/requirements_traceability.md), and [VERIFICATION_REPORT.md](VERIFICATION_REPORT.md) for full details.
