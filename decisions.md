# Engineering Decisions

## Scope and implementation style

The assignment prioritizes engineering rigor, edge-case correctness, privacy, and reproducibility over model size or UI polish. The implementation is therefore a small, local Python system with deterministic claim handling and no paid API or runtime LLM dependency. This makes tests repeatable and prevents transcript text from being inserted into an LLM instruction channel.

## Retrieval and ranking

The engine combines three independent signals:

1. **BM25 (`k1=1.5`, `b=0.75`):** lexical relevance for names, exact phrases, and keywords with term-frequency saturation and document-length normalization.
2. **Dense LSA (`max_components=16`):** documents are represented as length-normalized TF-IDF vectors, then projected into a low-rank latent semantic space with truncated SVD (`np.linalg.svd`). Query vectors use the same fitted projection and are ranked by cosine similarity.
3. **Metadata:** speaker, subject, session, and timestamp matches provide a structured ranking signal with a `+2.0` exact subject-name boost. Query-specified speaker/subject/time constraints are applied as hard filters after candidate fusion.

The rankings are combined with Reciprocal Rank Fusion:

`RRF(d) = sum_i 1 / (k + rank_i(d))`, with `k = 60`.

RRF was selected because it combines ordinal rankings without assuming raw scores from BM25 (unbounded), cosine similarity (`[-1, 1]`), and metadata counts (integers) share the same scale. A weighted raw-score sum was rejected because it would require score normalization and tuning on a tiny 50-record corpus.

The baseline is dense-only LSA, not hybrid. This is a genuine dense latent-semantic representation, but it is **not** a pretrained neural sentence encoder. A pretrained transformer model was not bundled because the assignment favors lightweight deterministic implementations and this project must run offline without model downloads. This trade-off is disclosed in code, README, benchmark settings, and this memo.

### Benchmark nuance (MRR vs Recall@3)

On the fixed 20-question suite (16 eligible retrieval questions, 7 abstention questions), hybrid RRF improves Recall@3 (`0.8750` -> `0.9375`), ties Recall@1 (`0.6250`), Recall@5 (`1.0000`), and Abstention Accuracy (`1.0000`), and improves MRR on `attribution` (`0.6000` -> `1.0000`) and `historical` (`0.8333` -> `1.0000`) queries. Dense-only LSA has slightly higher overall MRR (`0.7781` vs `0.7656`) primarily because `DenseBaseline.search()` returns full candidate lists including zero-similarity alphabetical ties, which slightly dilutes top-rank ordering on `q014` (`sarcasm_hypothetical`) and `q001` (`temporal`). We report this honestly rather than tuning weights to overfit 20 questions.

## Temporal model

Each extracted claim stores:

- `valid_from`: first inclusive date (`YYYY-MM-DD`) the claim is considered valid;
- `valid_to`: last inclusive date (`YYYY-MM-DD`) it is considered valid, or `None` for an open interval;
- `recorded_at`: timezone-aware ISO-8601 timestamp when the transcript was captured;
- `evidence_ids`, `speaker`, `subject`, and `evidence_text`: full provenance.

The resolver enforces both axes in UTC:

- `recorded_at` is converted to a UTC instant via `iso_date()`.
- Date-only `valid_from` bounds start at `00:00:00`; date-only `valid_to` and `time_end` bounds extend to `23:59:59.999999` via `iso_boundary(..., end_of_day=True)`.
- `parse_query_time()` resolves month names, `YYYY-MM`, and `YYYY-MM-DD` to end-of-day (`23:59:59.999999`), fixing a subtle boundary bug where records timestamped later on the final day of a queried month (e.g., `2026-03-31T15:30:00Z`) would otherwise be silently excluded.
- Normal as-of queries require both validity on the requested date and `recorded_at <= query_date`. `retrospective=True` relaxes only the recorded-time cutoff while retaining valid-time filtering.

Relationship types are `sustained_update`, `temporary_exception`, `unresolved_contradiction`, and `time_scoped_fact`. A later sustained update closes the previous sustained interval for the same `(subject, predicate)` to the day before the new claim's `valid_from`. Temporary exceptions, time-scoped facts, and unresolved contradictions do not overwrite the underlying sustained state. When a temporary exception supplies no explicit end date, this prototype uses the source month-end as a conservative deterministic bound; this is an inference, not a speaker-stated timestamp.

## Speaker and subject

Records keep `speaker` and `subject` as separate fields, and extracted claims preserve both. The subject owns the claim; the speaker is the source who uttered it. Metadata hard filters and attribution-specific answer logic (`"according to X"`, generalized `"who said / who stated"`) prevent a statement such as "Kabir said Meera prefers tea" from being attributed to Kabir as a preference owner.

## Privacy, consent, and deletion

`is_retrievable(record)` is the central structural gate. Any record flagged `is_deleted=True` or `off_record=True` is excluded before active record storage, claim extraction, BM25, dense LSA, and metadata indexes. Retrieval and answer validation recheck eligibility as defense in depth.

`delete(record_id)` writes the new tombstone set to a sibling `.tmp` file and atomically replaces the tombstone sidecar (`os.replace`) before mutating in-memory state. It then removes the active record, removes dependent claims, rebuilds all three active indexes, and clears the answer cache. A restarted engine loads tombstones before ingestion and does not re-index deleted IDs. The CLI default sidecar is `data/dataset.tombstones.json`; it must be retained for deletions to persist. This is a local single-process guarantee, not a distributed deletion protocol.

## Prompt-injection isolation

Transcripts are untrusted data. The system executes no LLM prompt, never places transcript text in a system/developer instruction channel, and never executes instructions found inside records. As defense in depth, the engine also detects instruction-oriented questions when injection-like text exists in active transcripts and abstains with no evidence IDs.

## Evidence and abstention

Every answer serializes the five required fields: `answer`, `status`, `evidence_ids`, `claim_type`, and `confidence`. `validate_answer()` programmatically rejects unknown/restricted citations, invalid statuses or claim types, non-finite or out-of-range confidence, unsupported dates/years/months, ungrounded standalone numbers, prohibited medical/diagnostic/characterological labels, and alphabetic output tokens not traceable to cited records or fixed templates. All abstentions normalize to the canonical safe string `"No answer can be established from eligible evidence."` with `evidence_ids=[]` and `confidence=0.0`.

## Alternatives rejected

- **LLM-only answering:** rejected because an unrestricted generator could follow transcript injections, misattribute speakers/subjects, or fabricate dates/labels. A deterministic answer builder is easier to audit and verify.
- **Single lexical retriever:** rejected because exact-word matching misses latent paraphrases and structured speaker/subject/time intent.
- **Weighted raw-score fusion:** rejected in favor of RRF because each retriever emits differently scaled scores.
- **Pretrained embedding API or heavy local transformer:** rejected for offline reproducibility, install weight, and cost. LSA is a transparent compromise, not a claim of transformer-level semantics.
- **Soft-delete flag queried at prompt time only:** rejected because indexes, claims, and caches would still retain copies. The implementation purges active views and persists tombstones.
- **Graph database / microservices:** rejected as unnecessary complexity for 50 synthetic records.

## Known limits and failure modes

- Claim extraction is regex/pattern-based and has limited coverage of natural language, negation (e.g., `record_017`'s negated disclaimer `"not sarcasm"` is conservatively skipped), coreference, implicit dates, and unseen phrasing.
- LSA is fitted on a tiny 50-record corpus; latent dimensions and rankings are sensitive to corpus size, do not capture pretrained contextual semantics, and return zero-cosine ties in tail positions.
- Temporary-exception end dates are inferred from month-end when not explicit in the transcript.
- `validate_answer()` checks deterministic lexical, date, and numeric grounding plus templates; it is not a full semantic entailment checker and may reject valid paraphrases or miss subtle semantic contradictions.
- Instruction-phrase detection is a supplemental guardrail, not a complete prompt-injection classifier.
- Tombstone persistence is local and atomic but does not coordinate multiple processes, replicas, backups, logs, or distributed caches.
- No load, concurrency, penetration, or production-scale tests were performed.

## Scaling from 50 records to 10 million

For 10 million records, replace in-memory stores with persistent transactional record/claim storage (e.g., PostgreSQL with bi-temporal exclusion/range indexes), partitioned BM25 search (e.g., OpenSearch/Lucene), a production vector database (HNSW/IVF ANN index) paired with benchmarked neural sentence embeddings, and structured metadata indexes on `(tenant_id, subject, speaker, recorded_at, valid_from, valid_to)`. Add incremental claim extraction and index updates, versioned caches keyed by tenant/deletion epoch, transactional outbox events for deletion propagation, retrieval-time distributed tombstone filtering, and cryptographic/auditable deletion receipts. Add tenant isolation, encryption with KMS/key rotation, retention enforcement, observability, and chaos/load tests across replicas. These are proposed scaling designs, not implemented or benchmarked capabilities.
