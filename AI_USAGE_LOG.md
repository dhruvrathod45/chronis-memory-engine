# AI Usage Log — Chronis Memory Engine

## Tools and models used

- **VS Code coding agent (initial implementation):** Used for the original repository implementation, synthetic dataset generation, test authoring, debugging, and initial documentation. The retained session transcript does not preserve the provider, model name, or exact version, so it is explicitly recorded as **unknown** rather than guessed.
- **ChatGPT (GPT-6) (follow-up audit):** Used in the prior review pass to inspect the initial ZIP against the Chronis assignment PDF, remediate confirmed gaps, add regression tests, refresh documentation, and generate the initial narrated walkthrough video (`Chronis_Walkthrough.mp4`).
- **Antigravity (Gemini Helium, High) (final master audit):** Used in this final pass to audit all source files line by line against the PDF, fix confirmed boundary/templating/grounding bugs, add interview-ready explanatory comments across the codebase, add 6 regression tests (33 -> 39 passing), regenerate benchmarks with consistent formatting and POSIX paths, synchronize all documentation, rebuild and visually verify the finalized walkthrough presentation (`Chronis_Walkthrough_Final.mp4`), and verify a clean extracted submission ZIP.
- **Local deterministic tools:** Python 3.13, NumPy, pytest, `imageio-ffmpeg`, Pillow, and local speech synthesis (for walkthrough narration only; never used by the Memory Engine itself). No paid LLM API, hosted embedding API, or network access is used at runtime.

## Purpose of AI assistance

AI tools were used to translate the assignment brief into a modular local Python implementation, construct synthetic transcripts and fixed evaluation questions, enforce pre-retrieval privacy and bi-temporal semantics, build and execute automated unit/red-team tests, calculate benchmarks, add clear technical comments, and produce documentation and the walkthrough presentation.

## Key prompts and refinements

1. **Initial build:** Implement the complete end-to-end Memory Engine from the 3-page Chronis PDF (synthetic data, structural privacy gate, hybrid retrieval, bi-temporal claims, grounded JSON answers, 8 adversarial tests, benchmarks, and docs).
2. **Follow-up PDF audit:** Re-verify every PDF requirement against the original ZIP, distinguish real leaks from abstention failures, persist deletion tombstones, and build a narrated walkthrough.
3. **Final master audit:** Inspect every source file independently, catch remaining edge-case bugs (end-of-day bi-temporal bounds, hardcoded templates, numeric validation, doc drift, overlapping video slide layout), add concise explanatory comments for technical interviews, re-run full verification, verify fresh ZIP extraction, and keep Git changes local for manual candidate approval.

## Actual AI-generated bugs caught and corrected

1. **Prior audit:** Sarcastic espresso text (`record_022`) was extracted as a `sustained_update` claim; `validate_answer()` accepted a fabricated date (`2027-01-01`) and prohibited labels (`lazy`, `dishonest`); temporary exceptions lacked explicit `valid_to` bounds; deletion did not persist tombstones across restarts. All fixed with regression tests.
2. **Final audit:**
   - `parse_query_time()` returned midnight (`00:00:00`), silently excluding claims recorded later on the final day of a queried month (e.g., `2026-03-31T15:30:00Z`), while date-only `valid_to` and `time_end` needed inclusive `23:59:59.999999` semantics. Fixed via `iso_boundary()` and end-of-day cutoffs (`test_month_end_and_end_of_day_timezone_cutoff`, `test_retrieve_time_end_date_only_is_inclusive`).
   - `AnswerBuilder` contained hardcoded `"tea over coffee"` and `"pancakes only on special occasions"` templates (the latter caused `"Did Meera prefer tea permanently?"` to emit `"pancakes"` and get rejected by `validate_answer`). Generalized both handlers dynamically (`test_who_said_generalizes_beyond_tea`, `test_permanent_exception_check_generalizes_beyond_pancakes`).
   - `validate_answer()` stripped digits before token grounding; added `_grounded_numbers()` to reject fabricated standalone numbers (`test_answer_validator_rejects_fabricated_standalone_number`, `test_answer_validator_rejects_non_finite_confidence`).
   - Existing video slide `03 / 11` had a visual layout overlap (`DESIGN PRINCIPLE` card covering the right end of the pipeline diagram). Fixed in `Chronis_Walkthrough_Final.mp4`.

## AI suggestion rejected (and why)

Early guidance suggested downloading a pretrained `sentence-transformers` model for dense retrieval. That suggestion was **rejected** to keep installation lightweight, strictly offline, deterministic, and free of large model downloads for this small 50-record assignment. Instead, the project uses corpus-fitted TF-IDF + truncated-SVD LSA alongside BM25 and metadata ranking via RRF (`k=60`), explicitly disclosing in code, README, benchmark settings, and `decisions.md` that LSA is not a pretrained neural encoder.

## Candidate contribution and independence

Based on the retained record, candidate Dhruv Rathod supplied the Chronis assignment specification, established the dedicated repository scope and branch (`dhruvrathod45/chronis-memory-engine`, `main`), directed each audit and acceptance pass, and retained manual control over final review, Git commits/pushes, and external submission. Code implementation, test authoring, commenting, documentation updates, and walkthrough rendering were AI-assisted and are transparently disclosed as such rather than claimed as solely hand-written. The candidate should personally review the final code and add any unrecorded independent work before submission.
