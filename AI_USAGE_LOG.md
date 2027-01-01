# AI Usage Log — Chronis Memory Engine

## Tools and models used

- **VS Code coding agent:** Used for the initial repository implementation, dataset generation, test authoring, debugging, and documentation. The retained session transcript identifies the VS Code agent workflow but does not preserve the provider, model name, or exact model version. This is recorded as unknown rather than guessed.
- **ChatGPT (GPT-6):** Used in the follow-up review to compare the repository against the supplied Chronis assignment PDF, inspect the implementation, identify gaps, make targeted corrections, add regression tests, update the disclosure and walkthrough materials, and verify the final package.
- **Local development tools:** Python, pytest, NumPy, the project's local verification and benchmark scripts, FFmpeg, and eSpeak. The application does not require a paid LLM API, hosted embedding API, or network access at runtime. eSpeak was used only to generate the narration in the accompanying walkthrough video; it is not part of the Memory Engine.

## Purpose of AI assistance

AI assistance was used to translate the assignment brief into a modular implementation, generate fictional transcripts and a fixed evaluation set, implement and refine privacy-aware retrieval and temporal logic, write automated tests, investigate test failures, calculate benchmark metrics, and prepare technical documentation and the walkthrough.

## Key prompts and refinements

1. The initial master instruction asked the coding agent to implement the complete end-to-end assignment against the provided Chronis PDF, including synthetic data, structural privacy, hybrid retrieval, bi-temporal claims, grounded answers, eight adversarial tests, benchmarks, and all required documents.
2. The follow-up review instruction required a line-by-line audit against the PDF, local execution of the tests and benchmark, fixes for confirmed gaps, and a fresh-package verification.
3. The audit refinements focused on sarcastic/hypothetical extraction, subject attribution, unsupported answers, fabricated dates and labels, temporary validity intervals, persistent deletion tombstones, and truthful pre-fix/post-fix reporting.

## AI-generated issues identified and corrected

The audit reproduced several defects in the initial package: a sarcastic espresso statement was incorrectly treated as a lasting preference; unrelated claims could contaminate an answer; the output validator accepted an unsupported character label and a fabricated date; and temporary exceptions lacked an explicit validity end. Regression tests were added for the corrected behavior. Persistent tombstone handling was also verified across an engine restart.

## AI-generated suggestion or approach not adopted

The implementation guidance discussed using a pretrained sentence-transformer for dense retrieval. The final project does not download or call a pretrained transformer. It uses offline corpus-fitted TF-IDF plus truncated-SVD latent semantic analysis, alongside BM25 and metadata signals. This keeps installation deterministic and model-download-free for the small synthetic assignment, while the README and decisions memo explicitly disclose that LSA is not a pretrained neural embedding model and may be less suitable at larger scale.

## Candidate's evidenced contribution and independence

The available work record supports that the candidate supplied the Chronis brief, chose the dedicated project scope, provided implementation and acceptance requirements, directed the coding-agent workflow, and requested an independent audit against the original PDF. The available record does **not** establish independent authorship of the implementation, tests, benchmark code, or documentation. Those tasks are therefore disclosed as AI-assisted; no independent code-authorship claim is made. The candidate should review the repository personally and be prepared to explain and defend its behavior in the technical walkthrough. Any additional independent work not reflected in the retained record should be added by the candidate before submission.

## Disclosure limitation

The exact provider/model used by the initial VS Code coding agent was not preserved in the available session transcript. It is intentionally identified as unknown rather than inferred. This log describes the retained evidence and should not be altered to imply a model identity or independent contribution that cannot be substantiated.
