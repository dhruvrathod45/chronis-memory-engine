# Architecture

## Components

- `memory_engine/models.py`: immutable `Record` and `Answer` dataclasses plus mutable bi-temporal `Claim` model keeping `speaker`, `subject`, and provenance separate.
- `memory_engine/validation.py`: JSONL parsing, 8-field schema checks, timezone-aware ISO-8601 validation, duplicate detection, and dataset coverage checks (40–60 records, >=3 speakers, >=6 months).
- `memory_engine/privacy.py`: centralized `is_retrievable(record)` structural gate excluding `is_deleted` and `off_record` records.
- `memory_engine/extraction.py`: deterministic regex claim extraction, non-factual (sarcasm/hypothetical) filtering before preference matching, relationship classification (`sustained_update`, `temporary_exception`, `unresolved_contradiction`, `time_scoped_fact`), conservative interval inference, and closure of superseded sustained states.
- `memory_engine/retrieval.py`: Okapi BM25 lexical retriever (`k1=1.5`, `b=0.75`), corpus-fitted TF-IDF + truncated-SVD dense LSA retriever (`max_components=16`), structured metadata retriever (`speaker`, `subject`, `session_id`, `timestamp` with exact subject boost), and Reciprocal Rank Fusion (`k=60`).
- `memory_engine/temporal.py`: UTC timestamp parsing (`iso_date`), inclusive date-only end-of-day boundary helper (`iso_boundary`), and bi-temporal `resolve_claims` supporting normal as-of and `retrospective=True` modes.
- `memory_engine/engine.py`: ingestion, persistent tombstone loading, active eligible store, broad RRF retrieval with hard speaker/subject/time filters, answer cache, end-of-day query-date parsing, and atomic `delete(record_id)`.
- `memory_engine/answer.py`: deterministic `AnswerBuilder` (generalized `"who said"` attribution, dynamic temporary-exception handling, contradiction and false-premise reporting, injection/abstention guards) and strict programmatic `validate_answer` (schema, confidence finiteness/range, citation eligibility, dates/years/months, standalone numbers, prohibited labels, and token grounding).
- `benchmark.py`: reproducible dense-only LSA vs hybrid RRF evaluation emitting POSIX-path JSON and 4-decimal Markdown reports.
- `cli.py`: JSON-only command-line interface for querying and tombstoning records.

## Data and privacy flow

1. Parse JSONL and validate required fields, types, timezone offsets, unique IDs/content, speaker count, and month coverage.
2. Load persisted tombstone IDs (if enabled) before ingesting records.
3. Apply `is_retrievable` before adding any record to the active in-memory store.
4. Extract claims exclusively from eligible active records.
5. Build BM25, dense LSA, and metadata indexes exclusively from eligible active records.
6. During retrieval, fuse three candidate rankings via RRF (`k=60`), re-check eligibility, and apply hard speaker, subject, and inclusive UTC time filters.
7. Resolve claims across both valid time (`valid_from`..`valid_to`) and recorded time (`recorded_at`).
8. Build a deterministic answer and run `validate_answer` against the allowed retrieved record set before caching or returning.

There is no LLM call or prompt construction anywhere in the engine. Transcript text remains untrusted data and cannot alter control flow. An additional query-level guard abstains cleanly when a query asks for instructions/commands while injection-like text exists in the active corpus.

## Retrieval and fusion

BM25 handles exact lexical matches; dense LSA projects TF-IDF vectors into a corpus-fitted truncated-SVD latent space scored by cosine similarity; metadata retrieval scores structured speaker/subject/session/timestamp matches. RRF (`k=60`) combines the three ordinal rankings without raw-score calibration. Explicit metadata and time constraints are enforced as hard post-fusion filters.

The baseline is dense-only LSA — **not** a pretrained neural sentence encoder. This distinction is documented in code, README, benchmark settings, and `decisions.md`.

## Bi-temporal claims

Claims retain `valid_from`, `valid_to`, and `recorded_at`. Date-only `valid_from` starts at `00:00:00` UTC; date-only `valid_to` and `time_end` extend inclusively to `23:59:59.999999` UTC. `parse_query_time` resolves month/day queries to end-of-day so events captured later on the final day of a month are never silently dropped. Normal historical as-of queries require both validity on the query date and `recorded_at <= query_date`; `retrospective=True` relaxes only the recorded-time cutoff.

## Deletion

`delete(record_id)` writes an updated tombstone array to a sibling `.tmp` file and atomically swaps it into place with `os.replace`, then removes the active record and dependent claims, rebuilds all three indexes, and clears `summary_cache`. New engine instances load the tombstone sidecar before ingestion and exclude those IDs. This provides durable single-process local deletion; distributed multi-replica deletion is proposed in `decisions.md`.
