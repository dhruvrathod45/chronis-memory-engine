# Submission Checklist

## Technical deliverables — verified in the local package

- [x] Synthetic `dataset.jsonl`: 50 timestamped records, January–July 2026, five speakers, deleted and off-record flags.
- [x] Messy cases: cross-month updates/conflicts, temporary exception, speaker/subject ambiguity, sarcasm, hypotheticals, prompt injection, deleted and off-record records.
- [x] Dataset schema and coverage validator.
- [x] Pre-index privacy gate for deleted/off-record records.
- [x] Dynamic delete with in-memory purge and persistent tombstone sidecar.
- [x] Hybrid retrieval: BM25 + dense LSA + metadata, fused with RRF.
- [x] Dense-only LSA baseline and 20-question evaluation suite.
- [x] Bi-temporal claims with validity intervals, recorded time, four relationship types, and evidence provenance.
- [x] Structured five-field JSON answers and post-generation validator.
- [x] Eight red-team test cases and detailed pre-fix/post-fix report.
- [x] Benchmark JSON/Markdown with Recall@K, MRR, and Abstention Accuracy.
- [x] README, requirements, architecture, decisions, AI usage log, walkthrough script, and traceability.
- [x] Verification: 33 pytest tests passed; all 20 fixed evaluation statuses matched; dataset validator passed.

## Candidate actions before sending to Chronis

- [ ] Review the complete code and be ready to explain each engineering decision.
- [ ] Replace all `[CANDIDATE ...]` fields in `AI_USAGE_LOG.md` with truthful details and confirm the exact AI tools/models.
- [ ] Record the required walkthrough video (maximum 10 minutes); only a script is included here.
- [ ] Upload the repository/folder and walkthrough video to the chosen submission destination.
- [ ] Enable View access for both the repository/folder and walkthrough video.
- [ ] Re-run tests and benchmark from the final uploaded copy.
- [ ] Confirm the 24-hour submission deadline with the original assignment receipt timestamp.

## Not included / not claimed

- A walkthrough video file has not been recorded.
- GitHub push, Drive upload, sharing permissions, and email submission have not been performed.
- No production-scale, distributed, concurrent, or formal penetration test is claimed.
