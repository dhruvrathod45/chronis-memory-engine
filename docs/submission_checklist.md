# Submission Checklist

## Technical deliverables — verified locally

- [x] Original Chronis assignment PDF (3 pages) reviewed completely.
- [x] Synthetic `data/dataset.jsonl`: 50 timestamped records, 5 speakers, 3 subjects, 7 months (Jan–Jul 2026), deleted and off-record entries.
- [x] Dataset schema, timezone-aware ISO-8601, duplicate, and coverage validation passing (`scripts/validate_dataset.py`).
- [x] Pre-index privacy gate for `is_deleted` and `off_record` records (`memory_engine/privacy.py`).
- [x] Dynamic tombstone deletion with atomic sidecar persistence, index rebuilds, claim removal, and cache clear.
- [x] Hybrid retrieval: BM25 + corpus-fitted TF-IDF/SVD dense LSA + metadata ranking, fused with RRF (`k=60`).
- [x] Dense-only LSA baseline and 20-question evaluation suite (`data/evaluation_questions.jsonl`).
- [x] Bi-temporal claims with inclusive end-of-day UTC cutoffs, `valid_from`/`valid_to`/`recorded_at`, 4 relationship types, and provenance chains.
- [x] Structured 5-field JSON answers and programmatic validator (citations, dates, years, months, standalone numbers, confidence, prohibited labels, token grounding).
- [x] Explanatory technical comments added across `memory_engine/`, `benchmark.py`, `cli.py`, `scripts/`, and `tests/`.
- [x] All 8 adversarial red-team cases + regression tests verified (`39 passed in pytest`).
- [x] Benchmark regenerated with POSIX paths and consistent 4-decimal reporting (`reports/benchmark_results.json`, `reports/benchmark_report.md`).
- [x] `README.md`, `decisions.md`, `AI_USAGE_LOG.md`, `VERIFICATION_REPORT.md`, `docs/architecture.md`, `docs/red_team_report.md`, `docs/requirements_traceability.md`, `docs/walkthrough_script.md` aligned with actual implementation and outputs.
- [x] Final walkthrough video (`Chronis_Walkthrough_Final.mp4`) regenerated, visually checked, audio-checked, and confirmed under 10 minutes.
- [x] Clean submission ZIP built under 100 MB (excluding `.git/`, `__pycache__/`, `.pytest_cache/`, `.venv/`, temporary files, and secrets) and verified by extracting into a fresh directory and running `python scripts/verify_all.py`.

## Candidate actions required before final submission

- [ ] Review the updated source code, comments, and `decisions.md` personally so you are ready to walk through and modify edge cases live in the 30–45 minute interview.
- [ ] Review `AI_USAGE_LOG.md` and add any additional personal independent contributions if applicable.
- [ ] Manually review, commit, and push local changes to `https://github.com/dhruvrathod45/chronis-memory-engine` (`main` branch) — no automatic push was performed.
- [ ] Confirm GitHub repository / Google Drive folder and walkthrough video have **View** access enabled.
- [ ] Confirm whether the AI-narrated technical presentation (`Chronis_Walkthrough_Final.mp4`) is acceptable or whether you prefer to record your own live voice/screen walkthrough.
- [ ] Submit within the assignment deadline window.
