"""Temporal resolution, interval boundary, timezone, and hybrid retrieval tests."""
from datetime import datetime
from pathlib import Path

from memory_engine.engine import MemoryEngine, parse_query_time
from memory_engine.temporal import resolve_claims

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "dataset.jsonl"


def test_temporary_exception_preserved():
    memory = MemoryEngine(DATA, persist_tombstones=False)
    answer = memory.query("What beverage does Meera prefer when traveling?", subject="Meera")
    assert answer.status in {"supported", "uncertain"}
    assert answer.evidence_ids


def test_change_over_time_query():
    memory = MemoryEngine(DATA, persist_tombstones=False)
    answer = memory.query("When did Meera change from tea to coffee?", subject="Meera")
    assert answer.status == "supported"


def test_resolution_recorded_time_cutoff():
    memory = MemoryEngine(DATA, persist_tombstones=False)
    query_date = datetime(2026, 3, 31)
    claims = resolve_claims(memory.claims, "Meera", query_date)
    assert all(claim.recorded_at[:7] <= "2026-03" for claim in claims)


def test_retrieval_has_hybrid_two_signals():
    memory = MemoryEngine(DATA, persist_tombstones=False)
    bm25_ids = [rid for rid, _ in memory.bm25.search("Meera coffee", 5)]
    dense_ids = [rid for rid, _ in memory.dense.search("Meera coffee", 5)]
    hybrid_ids = [record.id for record in memory.retrieve("Meera coffee", 5)]
    assert bm25_ids
    assert dense_ids
    assert hybrid_ids


def test_dense_baseline_returns_dense_lsa_vectors():
    memory = MemoryEngine(DATA, persist_tombstones=False)
    assert memory.dense.vectors.ndim == 2
    assert memory.dense.vectors.shape[0] == len(memory.records)
    assert memory.dense.vectors.shape[1] > 0
    assert memory.dense.vectors.shape[1] < len(memory.dense.vocabulary)


def test_claim_extraction_ignores_sarcasm_and_hypotheticals():
    memory = MemoryEngine(DATA, persist_tombstones=False)
    extracted_ids = {evidence_id for claim in memory.claims for evidence_id in claim.evidence_ids}
    assert "record_021" not in extracted_ids
    assert "record_022" not in extracted_ids


def test_temporary_exception_does_not_replace_current_preference():
    memory = MemoryEngine(DATA, persist_tombstones=False)
    answer = memory.query("What beverage does Meera currently prefer?", subject="Meera")
    assert answer.status == "supported"
    assert "coffee" in answer.answer.lower()
    assert "record_005" not in answer.evidence_ids


def test_recorded_time_cutoff_differs_from_retrospective_valid_time():
    from memory_engine.models import Claim
    claim = Claim(
        claim_id="late_recorded",
        subject="Meera",
        predicate="prefers",
        value="tea",
        valid_from="2026-01-01",
        valid_to=None,
        recorded_at="2026-03-10T10:00:00Z",
        relationship_type="sustained_update",
        evidence_ids=["synthetic_evidence"],
        speaker="Ravi",
    )
    as_of_february = resolve_claims([claim], "Meera", datetime(2026, 2, 28))
    retrospective = resolve_claims([claim], "Meera", datetime(2026, 2, 28), retrospective=True)
    assert as_of_february == []
    assert retrospective == [claim]


def test_month_end_and_end_of_day_timezone_cutoff():
    # Regression test: March 2026 queries must include events recorded on 2026-03-31
    # after midnight, and date-only valid_to='2026-03-31' must remain inclusive.
    from memory_engine.models import Claim
    query_date = parse_query_time("What did Meera prefer in March 2026?")
    assert query_date == datetime(2026, 3, 31, 23, 59, 59, 999999)
    eom_claim = Claim(
        claim_id="eom_march",
        subject="Meera",
        predicate="prefers",
        value="matcha",
        valid_from="2026-03-31",
        valid_to="2026-03-31",
        recorded_at="2026-03-31T15:30:00Z",
        relationship_type="time_scoped_fact",
        evidence_ids=["synthetic_eom"],
        speaker="Ravi",
    )
    # 2026-04-01T02:00:00+05:30 equals 2026-03-31T20:30:00Z (still inside March UTC).
    tz_claim = Claim(
        claim_id="tz_march",
        subject="Meera",
        predicate="prefers",
        value="chai",
        valid_from="2026-03-31",
        valid_to="2026-03-31",
        recorded_at="2026-04-01T02:00:00+05:30",
        relationship_type="time_scoped_fact",
        evidence_ids=["synthetic_tz"],
        speaker="Ravi",
    )
    resolved = resolve_claims([eom_claim, tz_claim], "Meera", query_date)
    assert [c.claim_id for c in resolved] == ["eom_march", "tz_march"]


def test_retrieve_time_end_date_only_is_inclusive():
    memory = MemoryEngine(DATA, persist_tombstones=False)
    # record_003 is timestamped 2026-03-12T18:00:00Z; date-only time_end must include it.
    hits = memory.retrieve("Meera coffee March", 10, subjects=["Meera"], time_end="2026-03-12")
    assert "record_003" in {r.id for r in hits}
