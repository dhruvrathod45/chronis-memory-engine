# Engineering Decisions

## Scope and implementation style

The assignment prioritizes engineering rigor, edge-case correctness, privacy, and reproducibility over model size or UI polish. The implementation is therefore a small, local Python system with deterministic claim handling and no paid API or runtime LLM dependency. This makes tests repeatable and prevents transcript text from being inserted into an LLM instruction channel.

## Retrieval and ranking

The engine combines three independent signals:

1. **BM25:** lexical relevance for names, exact phrases, and keywords.
2. **Dense LSA:** documents are represented as TF-IDF weighted vectors, then projected into a low-rank latent semantic space with truncated SVD. Query vectors use the same fitted projection and are ranked by cosine similarity.
3. **Metadata:** speaker, subject, session, and timestamp matches provide a structured ranking signal. Query-specified speaker/subject/time constraints are applied as hard filters after candidate fusion.

The rankings are combined with Reciprocal Rank Fusion:

`RRF(d) = sum_i 1 / (k + rank_i(d))`, with `k = 60`.

RRF was selected because it combines rankings without assuming the raw scores from BM25, cosine similarity, and metadata are calibrated to the same scale. A weighted raw-score sum was rejected because it would require score normalization and tuning on this very small corpus.

The baseline is dense-only LSA, not the hybrid. This is a genuine dense latent-semantic representation but **not** a pretrained neural sentence encoder. A pretrained model was not bundled because the assignment prefers lightweight deterministic implementations and this project must run offline without model downloads. This trade-off is visible in the benchmark configuration and report.

## Temporal model

Each extracted claim stores:

- `valid_from`: first date the claim is considered valid;
- `valid_to`: last date it is considered valid, or `None` for an open interval;
- `recorded_at`: timestamp when the transcript was captured;
- `evidence_ids`, `speaker`, `subject`, and `evidence_text`: provenance.

The resolver enforces both axes. For a normal as-of query, a claim must be valid on the requested date and must already have been recorded by that date. `retrospective=True` relaxes the recorded-time cutoff while retaining valid-time filtering, allowing an explicitly retrospective view of what later evidence says was true earlier.

Relationship types are `sustained_update`, `temporary_exception`, `unresolved_contradiction`, and `time_scoped_fact`. A later sustained update closes the previous sustained interval for the same subject/predicate. Temporary exceptions and time-scoped facts do not overwrite the underlying sustained state. When a source describes a temporary exception but supplies no end date, this synthetic implementation uses the source month-end as a conservative deterministic bound; this is an inference, not a timestamp explicitly stated by the speaker.

## Speaker and subject

A record keeps speaker and subject as separate fields. Extracted claims preserve both. The subject owns the claim; the speaker is only the source who uttered it. Metadata hard filters and attribution-specific answer logic prevent a statement such as “Kabir said Meera prefers tea” from being silently attributed to Kabir as a preference owner.

## Privacy, consent, and deletion

`is_retrievable(record)` is the central eligibility gate. A record flagged `is_deleted=True` or `off_record=True` is excluded before it enters active record storage, claim extraction, BM25, LSA, or metadata indexes. Retrieval and answer validation recheck eligibility as defense in depth.

`delete(record_id)` writes the new tombstone set to a temporary sidecar file and atomically replaces the tombstone file before mutating in-memory state. It then removes the active record, claims that cite it, rebuilds all active indexes, and clears the answer cache. A restarted engine loads the tombstone sidecar and does not re-index the record. The CLI default sidecar is `data/dataset.tombstones.json`; it must be retained for deletion to persist. This is a local single-process guarantee, not a distributed deletion protocol.

## Prompt-injection isolation

Transcripts are untrusted data. The system does not execute transcript text, construct an LLM prompt from it, or provide transcript text as system/developer instructions. The answer path additionally abstains when a query asks for instructions/commands and the eligible corpus contains instruction-like transcript content. The active injected fixture remains ordinary searchable transcript data but does not become an instruction source.

## Evidence and abstention

Every CLI answer serializes the five required fields: `answer`, `status`, `evidence_ids`, `claim_type`, and `confidence`. The validator rejects unknown/restricted citations, invalid status/claim types, invalid confidence, unsupported dates, disallowed medical/diagnostic/characterological labels, and output tokens not grounded in cited records or fixed answer templates. Abstentions return a fixed safe template and no evidence IDs.

## Alternatives rejected

- **LLM-only answering:** rejected because an unrestricted generator could follow transcript injections, misattribute people, or invent dates. A deterministic answer builder is easier to validate for the synthetic corpus.
- **A single lexical search method:** rejected because it would be weak on paraphrase and temporal/entity constraints.
- **Weighted raw-score fusion:** rejected in favor of RRF because each retriever emits differently scaled scores.
- **Paid embedding APIs or a large local model:** rejected for offline reproducibility, setup weight, and cost. LSA is a transparent compromise, not a claim of transformer-level semantics.
- **Database-only deletion flag:** rejected because active search indexes and caches could retain copies. The implementation purges active in-memory views and persists tombstone IDs.
- **Graph database / microservices:** rejected as unnecessary for 50 synthetic records.

## Known limits and failure modes

- Claim extraction is regex/pattern-based and has limited coverage of natural language, negation, coreference, implicit dates, and unseen phrasing.
- The LSA model is fitted on a tiny corpus; latent dimensions and rankings are unstable at larger scale and do not equal pretrained contextual embeddings.
- Temporary-exception end dates are inferred from month-end when not explicit in the transcript.
- The answer validator uses deterministic lexical grounding plus allowed templates; it is not a full semantic entailment checker and may reject valid paraphrases or fail to detect subtle semantic contradictions.
- Instruction-phrase detection is a guardrail for this deterministic prototype, not a complete prompt-injection classifier.
- Tombstone persistence is local and atomic but does not coordinate multiple processes, replicas, external backups, logs, or remote caches.
- No load, concurrency, privacy penetration, or production-scale test was performed.

## Scaling from 50 records to 10 million

For 10 million records, replace the in-memory stores with persistent transactional record/claim storage, partitioned BM25 indexes, a production vector database, and a metadata store with indexed subject/speaker/time dimensions. Use incremental embedding and claim updates, versioned caches, transactional outbox events for deletion propagation, distributed tombstone checks at retrieval time, and auditable deletion receipts. Add tenant-level authorization, encryption, key management, retention controls, observability, load tests, and consistency testing across replicas. A robust neural embedding model could be evaluated against LSA on domain-specific judged queries. These are proposed scaling changes, not implemented or benchmarked capabilities.
