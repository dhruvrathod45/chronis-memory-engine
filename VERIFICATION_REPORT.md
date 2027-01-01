# Chronis Assignment — Local Verification Report

**Against:** `Chronis_AI_ML_Internship(2).pdf` (three pages)

**Package:** `assignmentchronis`

## Verification environment

- Python 3.13.5
- NumPy 2.3.5
- pytest 9.0.2
- No external API key or pretrained-model download required.

## Results

| Check | Result |
|---|---|
| Dataset validation | PASS — 50 records, five speakers, seven months (Jan–Jul 2026), no schema errors |
| Automated tests | PASS — 33 passed, 0 failed, 0 skipped |
| Fixed evaluation statuses | PASS — 20/20 expected statuses matched |
| Benchmark execution | PASS — dense-only LSA and hybrid RRF outputs regenerated |
| Python compilation | PASS — `compileall` completed |
| One-command verification | PASS — `python scripts/verify_all.py` covers validation, tests, benchmark, evaluation statuses, and CLI smoke cases |
| CLI smoke tests | PASS — current, historical, travel exception, attribution, contradiction, and abstention examples executed |
| Persistent deletion | PASS — automated restart test verifies tombstones survive a new engine instance |
| Package dependency imports | PASS — NumPy and pytest are installed and satisfy `numpy>=1.24` and `pytest>=8.0` |

`python -m pip check` in the shared runner reports an unrelated pre-existing environment conflict: `moviepy 2.2.1` requires `pillow<12`, but `pillow 12.3.0` is installed. Neither `moviepy` nor Pillow is used or declared by this project. The project's declared NumPy and pytest dependencies import and run successfully. Use a clean virtual environment for an isolated install.

## Measured benchmark

| Backend | Recall@1 | Recall@3 | Recall@5 | MRR | Abstention accuracy |
|---|---:|---:|---:|---:|---:|
| Dense-only LSA | 0.625 | 0.875 | 1.000 | 0.778125 | 1.000 |
| Hybrid RRF | 0.625 | 0.9375 | 1.000 | 0.765625 | 1.000 |

- Recall/MRR denominator: 16 eligible evidence-bearing questions.
- Abstention denominator: 7 questions expected to return `insufficient_evidence` or `contradiction`.
- Hybrid improves Recall@3; dense-only LSA has slightly higher MRR. Results are for this small fixed synthetic corpus only.

## Walkthrough and disclosure status

- `AI_USAGE_LOG.md` has been completed from the retained session record. The original VS Code coding agent provider/model is explicitly marked unknown; no independent implementation authorship is claimed where the record does not establish it.
- `Chronis_Walkthrough.mp4` is included. It is 9 minutes 13 seconds, AI-narrated, and uses project-specific explanatory screens with verification output. It is not a webcam/desktop recording or the candidate's own voice.
- `scripts/build_walkthrough_video.py` and `docs/walkthrough_video_build.md` document how to regenerate it.

## Remaining candidate tasks

1. Review the implementation and be ready to explain every design trade-off.
2. Decide whether the AI-narrated walkthrough is acceptable or record a personal desktop walkthrough if required by the evaluator.
3. Choose the external publication destination and repository visibility. GitHub connection is not yet authorized; Google Drive is unavailable in this workspace.
4. Upload the repository/folder and video, then enable View access.
5. Re-run tests from the exact final remote submission copy after publishing.

## Verdict

**Local technical package: verified against the stated requirements for this synthetic implementation.**

**External submission: not complete yet.** The AI usage log and an AI-narrated walkthrough video are included. No GitHub/Drive upload or external sharing permission change has been performed; the user must select the publication destination and authorize the account connection. Known design limits are documented in `decisions.md`.
