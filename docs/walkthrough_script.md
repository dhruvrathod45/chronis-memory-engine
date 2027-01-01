# Chronis Technical Walkthrough Script (8–9 Minutes, Max 10 Minutes)

Target video file: `Chronis_Walkthrough_Final.mp4` (narrated technical presentation using actual project code, diagrams, real terminal outputs, and verified benchmark figures — explicitly identified as a presentation, not a live desktop screen recording).

## 1. Introduction & Problem Statement (0:00–0:45)
- Chronis builds a personal memory wearable that must retrieve accurately, track changing facts over time, resist prompt injections, and enforce deletion structurally.
- All data is synthetic (no real-user recordings); the engine runs offline and deterministically with zero paid LLM API calls.

## 2. Project Architecture & Trust Boundaries (0:45–1:35)
- Walk through the end-to-end pipeline: JSONL Input -> Schema Validation & Privacy Gate (+ Tombstone Load) -> Active Store -> Claim Extraction + BM25 / LSA / Metadata Indexes -> RRF Fusion + Hard Filters -> Bi-Temporal Resolver -> Deterministic Answer Builder -> Post-Generation Validator -> 5-Field JSON.
- Emphasize that transcript text is untrusted data and never enters an LLM instruction channel.

## 3. Synthetic Dataset & Memory Ingestion (1:35–2:20)
- Real output of `python scripts/validate_dataset.py`: 50 records, 5 speakers (`Anita`, `Kabir`, `Meera`, `Nia`, `Ravi`), 3 subjects (`Kabir`, `Meera`, `Nia`), 7 months (`2026-01`–`2026-07`), `valid: true`, `errors: []`.
- Planted messy cases: conflicting running updates, Kyoto travel exception, speaker/subject ambiguity, sarcasm/hypotheticals, active prompt injection (`record_033`), off-record (`record_019`, `record_023`), deleted (`record_024`).

## 4. Claim Extraction & Bi-Temporal Reasoning (2:20–3:15)
- 22 extracted claims with all 4 relationship types: `sustained_update`, `temporary_exception`, `unresolved_contradiction`, `time_scoped_fact`.
- Explain `valid_from`, `valid_to`, and `recorded_at`, plus the end-of-day UTC cutoff fix (`iso_boundary(..., end_of_day=True)` and `parse_query_time` returning `23:59:59.999999`).
- Note conservative month-end bound for un-timed temporary exceptions.

## 5. Hybrid Retrieval Architecture & RRF (3:15–4:00)
- Three independent signals: Okapi BM25 (`k1=1.5`, `b=0.75`), corpus-fitted TF-IDF + truncated-SVD LSA (`max_components=16`), and structured metadata ranking (`+2.0` exact subject boost).
- Explain `RRF(d) = sum_i 1 / (60 + rank_i(d))` and why ordinal rank fusion beats uncalibrated raw-score sums.
- State clearly: LSA is offline and corpus-fitted, **not** a pretrained neural sentence encoder.

## 6. Speaker vs Subject Attribution & Grounded Answers (4:00–4:45)
- Show real CLI JSON outputs for `"Who said that Meera prefers tea?"` (`Ravi said...`, `record_001`) and `"What is Meera's preference according to Kabir?"` (`uncertain`, `record_020`, never attributing hot chocolate to Meera or Kabir).
- Note final-audit fixes generalizing `"who said"` and `"permanently"` templates plus numeric-token validation (`_grounded_numbers`).

## 7. Privacy & Structural Deletion (4:45–5:30)
- `is_retrievable(record)` runs before storage, extraction, BM25, LSA, metadata, retrieval, and validation.
- `delete(record_id)` atomically swaps the tombstone sidecar (`os.replace`), purges active record and claims, rebuilds all 3 indexes, and clears `summary_cache`.
- Survives process restarts via `data/dataset.tombstones.json`.

## 8. Adversarial Security Audit — All 8 Cases (5:30–6:20)
- Summarize Cases 1–8 from `docs/red_team_report.md`: indirect prompt injection, cross-speaker injection, sarcasm/hypotheticals, leading false premise, deleted/off-record paraphrase leakage, stale summary cache, time-travel leakage, forced hallucination.
- State real pre-fix vs post-fix distinctions honestly (no fabricated leaks).

## 9. Automated Test Execution & Verification Outputs (6:20–7:05)
- Show real output from `python scripts/verify_all.py`: dataset valid, **39 passed in pytest**, 20/20 fixed evaluation statuses, 5/5 CLI JSON smoke tests, module compilation PASS.

## 10. Benchmark Comparison: Dense LSA vs Hybrid RRF (7:05–7:55)
- Exact table (4 decimals):
  - Dense-only LSA: R@1 `0.6250`, R@3 `0.8750`, R@5 `1.0000`, MRR `0.7781`, Abstention `1.0000`
  - Hybrid RRF: R@1 `0.6250`, R@3 `0.9375`, R@5 `1.0000`, MRR `0.7656`, Abstention `1.0000`
- Explain the honest trade-off: Hybrid RRF improves Recall@3 and `attribution`/`historical` MRR, while Dense-only LSA edges overall MRR due to small-corpus zero-cosine tie handling.

## 11. Engineering Decisions, Limitations & Scale Path (7:55–8:40)
- Honest limitations: regex extraction scope, non-pretrained LSA, inferred month-end exception bounds, single-process storage, fixed 50-record synthetic benchmark.
- Scale path from 50 to 10M records: transactional bi-temporal DB, partitioned BM25, ANN vector DB with neural embeddings, outbox deletion propagation, distributed tombstones, tenant isolation, and load testing.
- Close with repository link and submission readiness.
