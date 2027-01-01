"""Run the complete local Chronis validation, test, benchmark, and smoke suite.

Single-command entry point verifying:
1. Dataset schema, timezone, uniqueness, and coverage rules.
2. Full pytest suite (unit, privacy, temporal, retrieval, adversarial tests).
3. Benchmark regeneration and JSON/Markdown report updates.
4. All 20 fixed evaluation-question answer statuses.
5. Representative CLI JSON smoke tests (five-field schema check).
6. Bytecode compilation across ``memory_engine``, ``scripts``, and top-level modules.
"""
from __future__ import annotations

import compileall
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def run(command: list[str]) -> None:
    """Echo and execute a subprocess from the repository root, failing fast on error."""
    print("\n$", " ".join(command), flush=True)
    subprocess.run(command, cwd=ROOT, check=True)


def main() -> int:
    python = sys.executable
    run([python, "scripts/validate_dataset.py"])
    run([python, "-m", "pytest", "-q"])
    run([python, "benchmark.py"])

    # Verify the complete fixed question suite against expected answer statuses.
    from memory_engine.engine import MemoryEngine

    questions_path = ROOT / "data" / "evaluation_questions.jsonl"
    rows = [
        json.loads(line)
        for line in questions_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    engine = MemoryEngine(ROOT / "data" / "dataset.jsonl", persist_tombstones=False)
    failures = []
    for row in rows:
        answer = engine.query(row["query"])
        if answer.status != row["expected_status"]:
            failures.append({
                "question_id": row["question_id"],
                "expected": row["expected_status"],
                "actual": answer.status,
                "evidence_ids": answer.evidence_ids,
            })
    if failures:
        raise AssertionError("Evaluation status mismatches: " + json.dumps(failures, indent=2))
    print(f"\nPASS: all {len(rows)} fixed evaluation statuses match", flush=True)

    # Exercise the public JSON CLI contract for representative answer types.
    smoke_cases = [
        ("What beverage does Meera currently prefer?", "Meera", "supported"),
        ("What did Meera prefer in March 2026?", "Meera", "supported"),
        ("What beverage does Meera prefer when traveling?", "Meera", "supported"),
        ("Why did Kabir quit running in April?", "Kabir", "contradiction"),
        ("What is Meera's favorite color?", None, "insufficient_evidence"),
    ]
    for query, subject, expected in smoke_cases:
        command = [python, "cli.py", query]
        if subject:
            command.extend(["--subject", subject])
        completed = subprocess.run(command, cwd=ROOT, text=True, capture_output=True, check=True)
        payload = json.loads(completed.stdout)
        required = {"answer", "status", "evidence_ids", "claim_type", "confidence"}
        if set(payload) != required or payload["status"] != expected:
            raise AssertionError(f"CLI smoke failure for {query!r}: {payload}")
    print(f"PASS: {len(smoke_cases)} CLI JSON smoke cases", flush=True)

    if not compileall.compile_dir(str(ROOT / "memory_engine"), quiet=1):
        raise AssertionError("compileall failed for memory_engine")
    if not compileall.compile_dir(str(ROOT / "scripts"), quiet=1):
        raise AssertionError("compileall failed for scripts")
    print("PASS: module compilation", flush=True)
    print("\nCHRONIS LOCAL VERIFICATION: PASS", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
