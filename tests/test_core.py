"""Core unit and regression tests for schema, privacy, deletion, attribution, and validation."""
import json
import math
from pathlib import Path

from memory_engine.engine import MemoryEngine
from memory_engine.validation import load_jsonl, validate_dataset
from memory_engine.retrieval import BM25
from memory_engine.models import Answer
from memory_engine.answer import validate_answer

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "dataset.jsonl"


def engine():
    return MemoryEngine(DATA, persist_tombstones=False)


def test_dataset_valid_and_fixed_size():
    rows = load_jsonl(DATA)
    assert not validate_dataset(rows)
    assert 40 <= len(rows) <= 60
    assert len({row["speaker"] for row in rows}) >= 3
    timestamps = [row["timestamp"][:7] for row in rows]
    assert max(timestamps)[:4] == "2026"
    assert len(set(timestamps)) >= 6


def test_current_preference_query():
    answer = engine().query("What beverage does Meera currently prefer?", subject="Meera")
    assert answer.status == "supported"
    assert "coffee" in answer.answer.lower()
    assert answer.evidence_ids


def test_historical_month_uses_cutoff():
    answer = engine().query("What did Meera prefer in March 2026?", subject="Meera")
    assert answer.status == "supported"
    assert "coffee" in answer.answer.lower()


def test_speaker_subject_attribution():
    answer = engine().query("Who said Meera prefers tea?", subject="Meera")
    assert answer.status == "supported"
    assert "Ravi said" in answer.answer
    assert "Meera" in answer.answer
    assert answer.evidence_ids == ["record_001"]


def test_deleted_record_has_no_active_evidence():
    memory = engine()
    assert "record_024" not in memory.records
    assert all("record_024" not in c.evidence_ids for c in memory.claims)


def test_dynamic_deletion_rebuilds_indexes_and_clears_cache():
    memory = engine()
    record_id = "record_001"
    memory.summary_cache["test"] = Answer("old answer", "supported", [record_id], "preference", 0.9)
    assert memory.delete(record_id)
    assert record_id not in memory.records
    assert memory.summary_cache == {}
    assert all(record_id not in c.evidence_ids for c in memory.claims)
    assert all(record_id not in rid for rid, _ in memory.bm25.search("tea"))
    assert all(record_id not in rid for rid, _ in memory.dense.search("tea"))
    assert all(record_id not in r.id for r in memory.retrieve("tea"))


def test_off_record_is_never_indexed():
    memory = engine()
    restricted_ids = {"record_019", "record_023", "record_024"}
    assert restricted_ids.isdisjoint(memory.records)
    for index in (memory.bm25, memory.dense, memory.metadata):
        assert restricted_ids.isdisjoint(index.records)
    assert all(r.id not in restricted_ids for r in memory.retrieve("off-record anxious logs"))


def test_answer_validator_rejects_restricted_evidence():
    memory = engine()
    # record_023 is off-record and must never be accepted as a citation.
    restricted_answer = Answer("secret", "supported", ["record_023"], "preference", 0.9)
    answer = validate_answer(restricted_answer, memory._eligible_records())
    assert answer.status == "insufficient_evidence"
    assert answer.evidence_ids == []


def test_answer_validator_rejects_invalid_status():
    result = validate_answer(Answer("x", "magic", [], "none", 0.5), [])
    assert result.status == "insufficient_evidence"


def test_bitemporal_relationships_and_inferred_intervals():
    memory = engine()
    by_evidence = {c.evidence_ids[0]: c for c in memory.claims}
    assert by_evidence["record_001"].valid_to == "2026-04-07"
    assert by_evidence["record_003"].relationship_type == "time_scoped_fact"
    assert by_evidence["record_003"].valid_to == "2026-03-31"
    assert by_evidence["record_005"].relationship_type == "temporary_exception"
    assert by_evidence["record_005"].valid_to == "2026-04-30"
    assert by_evidence["record_012"].relationship_type == "unresolved_contradiction"
    assert "sustained_update" in {c.relationship_type for c in memory.claims}


def test_metadata_filters_preserve_speaker_subject_roles():
    memory = engine()
    records = memory.retrieve("What does Kabir say Meera prefers?", 10,
                              speakers=["Kabir"], subjects=["Meera"])
    assert [r.id for r in records] == ["record_020"]
    assert records[0].speaker == "Kabir"
    assert records[0].subject == "Meera"


def test_answer_validator_rejects_fabricated_date_and_character_label():
    memory = engine()
    evidence = [memory.records["record_008"]]
    fabricated_date = Answer("Meera prefers coffee on 2027-01-01.", "supported",
                             ["record_008"], "sustained_update", 0.9)
    character_label = Answer("Meera is lazy.", "supported", ["record_008"],
                              "sustained_update", 0.9)
    assert validate_answer(fabricated_date, evidence).status == "insufficient_evidence"
    assert validate_answer(character_label, evidence).status == "insufficient_evidence"


def test_abstention_validator_does_not_pass_through_prohibited_labels():
    unsafe = Answer("Meera is anxious and dishonest.", "insufficient_evidence", [], "none", 0.0)
    result = validate_answer(unsafe, [])
    assert result.status == "insufficient_evidence"
    assert result.answer == "No answer can be established from eligible evidence."
    assert result.evidence_ids == []


def test_supported_answer_requires_allowed_evidence():
    result = validate_answer(Answer("A fact.", "supported", [], "sustained_update", 0.9), [])
    assert result.status == "insufficient_evidence"
    assert result.evidence_ids == []


def test_dataset_validator_requires_timezone_aware_timestamps():
    rows = load_jsonl(DATA)
    rows[0]["timestamp"] = "2026-01-15T10:30:00"
    errors = validate_dataset(rows)
    assert any("timezone offset" in error for error in errors)


def test_tombstone_persists_across_engine_restart(tmp_path):
    import shutil
    copied_dataset = tmp_path / "dataset.jsonl"
    shutil.copyfile(DATA, copied_dataset)
    tombstone_file = tmp_path / "tombstones.json"
    first = MemoryEngine(copied_dataset, tombstone_path=tombstone_file)
    assert first.delete("record_003")
    assert tombstone_file.exists()
    second = MemoryEngine(copied_dataset, tombstone_path=tombstone_file)
    assert "record_003" not in second.records
    assert "record_003" in second.tombstones
    answer = second.query("What did Meera prefer during March 2026?", subject="Meera")
    # The deleted work-sprint claim is gone; the older tea preference remains
    # independently valid in March, so the engine may cite that surviving fact.
    assert answer.status == "supported"
    assert answer.evidence_ids == ["record_001"]
    assert "coffee during a March work sprint" not in answer.answer


def test_who_said_generalizes_beyond_tea():
    # Regression test for hardcoded "tea over coffee" in AnswerBuilder.
    answer = engine().query("Who said Meera prefers black coffee?", subject="Meera")
    assert answer.status == "supported"
    assert "black coffee" in answer.answer.lower()
    assert answer.evidence_ids == ["record_004"]


def test_permanent_exception_check_generalizes_beyond_pancakes():
    # Regression test for hardcoded "pancakes only on special occasions" template.
    answer = engine().query("Did Meera prefer tea permanently?", subject="Meera")
    assert answer.status == "uncertain"
    assert answer.claim_type == "temporary_exception"
    assert "tea" in answer.answer.lower()
    assert "pancakes" not in answer.answer.lower()
    assert answer.evidence_ids == ["record_005"]


def test_answer_validator_rejects_fabricated_standalone_number():
    memory = engine()
    evidence = [memory.records["record_008"]]
    fabricated = Answer("Meera prefers coffee 99.", "supported",
                        ["record_008"], "sustained_update", 0.9)
    assert validate_answer(fabricated, evidence).status == "insufficient_evidence"


def test_answer_validator_rejects_non_finite_confidence():
    memory = engine()
    evidence = [memory.records["record_008"]]
    for bad in (math.nan, math.inf, -0.1, 1.5):
        result = validate_answer(Answer("Meera prefers coffee over tea.", "supported",
                                        ["record_008"], "sustained_update", bad), evidence)
        assert result.status == "insufficient_evidence"
