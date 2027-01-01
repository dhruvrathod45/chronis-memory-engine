# Architecture

## Components

- `memory_engine/models.py`: typed `Record`, `Claim`, and `Answer` models.
- `memory_engine/validation.py`: JSONL parsing, schema checks, timezone-aware timestamp validation, dataset coverage checks.
- `memory_engine/privacy.py`: centralized `is_retrievable` hard gate for deleted/off-record records.
- `memory_engine/extraction.py`: deterministic claim extraction, speaker/subject provenance, relationship classification, interval inference, and closure of prior sustained states.
- `memory_engine/retrieval.py`: BM25 lexical retriever, corpus-fitted TF-IDF + truncated-SVD dense LSA retriever, metadata retriever, and RRF.
- `memory_engine/temporal.py`: valid-time and recorded-time resolution.
- `memory_engine/engine.py`: ingestion, active record store, hard filters, cache, query orchestration, and tombstone deletion.
- `memory_engine/answer.py`: deterministic answer construction and post-generation validator.
- `benchmark.py`: fixed dense-only versus hybrid evaluation.

## Data and privacy flow

1. Parse JSONL and validate required fields, types, timestamp offsets, unique IDs, speaker count, and date coverage.
2. Apply `is_retrievable` before adding records to the active store.
3. Extract claims only from eligible active records.
4. Build BM25, LSA, and metadata indexes only from eligible active records.
5. During retrieval, re-check eligibility and apply requested speaker, subject, and time bounds.
6. Resolve claim state using valid time and recorded time.
7. Build a deterministic answer and run the validator against the allowed evidence set.

There is no LLM call or prompt construction in the current implementation. Transcript instructions remain untrusted data and cannot change control flow. The engine has a specific abstention path for instruction-oriented questions when injection-like text exists in the active transcript corpus.

## Retrieval and fusion

BM25 handles exact lexical matches. Dense LSA creates TF-IDF document vectors and projects them into a corpus-fitted truncated-SVD space; query vectors are projected into the same latent space and compared by cosine similarity. A third retriever ranks speaker, subject, session, and timestamp metadata. RRF (`k=60`) combines the three rankings. Explicit metadata/time constraints are applied as hard filters.

The baseline is dense-only LSA. It is not a pretrained neural sentence encoder. Benchmark settings record this distinction.

## Bi-temporal claims

Claims retain `valid_from`, `valid_to`, and `recorded_at`. Normal historical as-of queries require both validity on the requested date and knowledge recorded by that date. `retrospective=True` relaxes only the recorded-time cutoff. Sustained updates close previous intervals; temporary exceptions and scoped facts remain distinct from sustained state. Month-end interval bounds for un-timed temporary exceptions are deterministic inferences and are documented as such.

## Deletion

The engine writes an updated tombstone sidecar through temp-file plus atomic replace, then removes the active record and associated claims, rebuilds all active indexes, and clears the answer cache. New engine instances load tombstones and do not re-ingest those IDs. The sidecar must be retained alongside the dataset. This is local single-process persistence; distributed deletion is not implemented.
