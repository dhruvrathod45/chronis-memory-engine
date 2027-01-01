# Chronis PDF — Requirement Traceability

This matrix maps the uploaded three-page Chronis brief to the completed local project. “Verified” refers to local execution in this package; it does not mean a video or remote submission has been completed.

| PDF requirement | Implementation / evidence | Status |
|---|---|---|
| 40–60 synthetic entries, six months, three speakers, messy cases (p.1) | `data/dataset.jsonl`, `scripts/generate_data.py`, `scripts/validate_dataset.py`; 50 records, five speakers, Jan–Jul 2026 | Verified |
| Schema fields and valid timestamps (p.1) | `memory_engine/models.py`, `memory_engine/validation.py`; ISO-8601 timezone-aware timestamps, unique IDs, flags | Verified |
| Deleted/off-record filtered before indexing/retrieval/ranking/cache/prompt (p.1) | `memory_engine/privacy.py`, `engine.py`; no LLM prompt is constructed in this deterministic implementation | Verified for implemented pipeline |
| Dynamic deletion from all indexes and summary caches (p.1) | `MemoryEngine.delete`, `test_6...`, persistent tombstone restart test | Verified locally |
| Hybrid retrieval with at least two signals and reranking (p.1) | `retrieval.py`: BM25 + dense LSA + metadata; RRF `k=60` | Verified |
| Speaker versus subject (p.1) | Record/claim fields, metadata hard filters, attribution tests | Verified for fixed fixtures |
| Dense/semantic-only baseline and >=15 questions (p.1) | `retrieve_dense_only`, `data/evaluation_questions.jsonl` (20 questions) | Verified |
| Recall@K, MRR, Abstention Accuracy (p.1) | `benchmark.py`, `reports/benchmark_results.json`, `reports/benchmark_report.md` | Verified |
| `valid_from`, `valid_to`, `recorded_at` and four claim types (p.2) | `models.py`, `extraction.py`, `temporal.py`; interval and bitemporal tests | Verified for fixed fixtures; end date sometimes inferred |
| Five-field structured JSON and validator (p.2) | `Answer.as_dict`, `answer.py`, CLI; validator tests | Verified |
| Eight adversarial pytest cases plus pre-fix/root-cause/post-fix documentation (p.2) | `tests/test_adversarial.py`, `docs/red_team_report.md` | Verified; several attacks did not reproduce disclosure pre-fix and are stated as such |
| `decisions.md` and one-page AI log (p.2) | Root `decisions.md`, `AI_USAGE_LOG.md` | Drafted; candidate must verify AI disclosure placeholders |
| README, dependency file, dataset, tests, benchmark, docs (p.3) | Root files, `data/`, `tests/`, `reports/`, `docs/`, `scripts/verify_all.py` | Verified |
| Maximum 10-minute walkthrough video and View access (p.2–3) | `docs/walkthrough_script.md`; no video or remote sharing operation in this package | Candidate action required |

## Important interpretation notes

- The local dense baseline is corpus-fitted TF-IDF + truncated-SVD LSA, not a pretrained neural sentence transformer. This is disclosed in code, README, benchmark settings, and decisions.
- The system has no LLM call or prompt construction; transcript injection is tested as untrusted data in a deterministic retrieval/answer path.
- The red-team report does not pretend every baseline issue caused a privacy leak. It distinguishes false answers, missing persistent tombstones, and attacks where disclosure was not reproduced.
