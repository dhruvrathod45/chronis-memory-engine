"""In-memory Chronis Memory Engine with privacy-first indexing and durable tombstones.

End-to-end orchestration flow:
1. Validate raw JSONL dataset (schema, timezone offsets, duplicates, coverage).
2. Load persisted deletion tombstones (if enabled) before any record enters RAM.
3. Filter every record through ``is_retrievable`` (excluding ``is_deleted`` and
   ``off_record`` rows) before storing, extracting claims, or indexing.
4. Build three independent indexes (BM25, TF-IDF/SVD LSA, metadata).
5. On ``query()``, fuse all three signals with RRF, enforce hard speaker,
   subject, time, and consent filters, resolve bi-temporal claims, build a
   deterministic answer, and run strict post-generation validation.
6. On ``delete(id)``, atomically persist the tombstone sidecar first, then
   purge the record, its claims, all three indexes, and the answer cache.
"""
import calendar
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Optional

from .models import Answer, Record
from .validation import load_jsonl, record_from_dict, validate_dataset
from .privacy import is_retrievable
from .retrieval import BM25, DenseBaseline, MetadataRetriever, rrf
from .extraction import extract_claims
from .temporal import resolve_claims, iso_date, iso_boundary
from .answer import AnswerBuilder, validate_answer


def parse_query_time(query: str) -> Optional[datetime]:
    """Parse an explicit ISO date, YYYY-MM month, or month name into an end-of-day cutoff.

    Returning ``23:59:59.999999`` (end-of-day) instead of midnight ensures that
    a query such as "What happened in March 2026?" or "as of 2026-03-31" does
    not silently drop records timestamped later on March 31 (e.g., ``15:30:00Z``).
    """
    month_match = re.search(r"\b(20\d{2})-(0[1-9]|1[0-2])(?:-(0[1-9]|[12]\d|3[01]))?\b", query)
    if month_match:
        year, month, day = month_match.groups()
        resolved_day = int(day) if day else calendar.monthrange(int(year), int(month))[1]
        return datetime(int(year), int(month), resolved_day, 23, 59, 59, 999999)
    months = {name.lower(): i for i, name in enumerate(calendar.month_name) if name}
    for name, number in months.items():
        if re.search(rf"\b{name}\b", query, re.I):
            year_match = re.search(r"\b20\d{2}\b", query)
            year = int(year_match.group()) if year_match else 2026
            day = calendar.monthrange(year, number)[1]
            return datetime(year, number, day, 23, 59, 59, 999999)
    return None


class MemoryEngine:
    """Single-process, privacy-enforcing, bi-temporal memory engine."""

    def __init__(
        self,
        dataset_path: str | Path,
        *,
        tombstone_path: str | Path | None = None,
        persist_tombstones: bool = True,
    ):
        self.dataset_path = Path(dataset_path)
        self.persist_tombstones = persist_tombstones
        # Store tombstones alongside the dataset by default so deletions survive
        # process restarts without mutating the source JSONL fixture.
        self.tombstone_path = (
            Path(tombstone_path)
            if tombstone_path is not None
            else self.dataset_path.with_name(self.dataset_path.stem + ".tombstones.json")
        )
        rows = load_jsonl(self.dataset_path)
        errors = validate_dataset(rows)
        if errors:
            raise ValueError("Invalid dataset: " + "; ".join(errors))

        # Load persisted tombstones BEFORE ingesting records so previously
        # deleted IDs never re-enter active memory, claims, or search indexes.
        self.tombstones: set[str] = set()
        if self.persist_tombstones and self.tombstone_path.exists():
            stored = json.loads(self.tombstone_path.read_text(encoding="utf-8"))
            if not isinstance(stored, list) or any(not isinstance(value, str) for value in stored):
                raise ValueError("Tombstone store must be a JSON array of record IDs")
            self.tombstones = set(stored)

        # Structural pre-index privacy gate: restricted or tombstoned records
        # are dropped here and never enter claims, BM25, LSA, metadata, or cache.
        self.records: dict[str, Record] = {}
        for row in rows:
            record = record_from_dict(row)
            if is_retrievable(record) and record.id not in self.tombstones:
                self.records[record.id] = record

        self.claims = extract_claims(self.records.values())
        self._rebuild_indexes()
        self.answer_builder = AnswerBuilder()
        self.summary_cache: dict[str, Answer] = {}

    def _rebuild_indexes(self) -> None:
        """Rebuild all three retrieval indexes exclusively from currently eligible records."""
        eligible = [r for r in self.records.values() if is_retrievable(r)]
        self.bm25 = BM25(eligible)
        self.dense = DenseBaseline(eligible)
        self.metadata = MetadataRetriever(eligible)

    def _eligible_records(self) -> list[Record]:
        """Return a fresh list of privacy-eligible active records."""
        return [r for r in self.records.values() if is_retrievable(r)]

    def retrieve(
        self,
        query: str,
        limit: int = 10,
        speakers: Optional[list[str]] = None,
        subjects: Optional[list[str]] = None,
        time_start: Optional[str] = None,
        time_end: Optional[str] = None,
    ) -> list[Record]:
        """Run hybrid RRF retrieval followed by hard metadata, time, and consent filters.

        Fusing broadly first (`candidate_limit = max(limit * 3, len(records))`)
        ensures strict hard filters (speaker/subject/time window) do not starve
        the result list when matching records sit just outside the top ``limit``.
        """
        candidate_limit = max(limit * 3, len(self.records))
        rankings = [
            self.bm25.search(query, candidate_limit),
            self.dense.search(query, candidate_limit),
            self.metadata.search(query, candidate_limit),
        ]
        ids = rrf(rankings)[:candidate_limit]
        allowed_speakers = {x.casefold() for x in speakers} if speakers else None
        allowed_subjects = {x.casefold() for x in subjects} if subjects else None
        start_bound = iso_boundary(time_start, end_of_day=False) if time_start else None
        end_bound = iso_boundary(time_end, end_of_day=True) if time_end else None

        records = []
        for rid in ids:
            record = self.records.get(rid)
            # Defense-in-depth recheck against active storage and consent flags.
            if record is None or not is_retrievable(record):
                continue
            if allowed_speakers is not None and record.speaker.casefold() not in allowed_speakers:
                continue
            if allowed_subjects is not None and record.subject.casefold() not in allowed_subjects:
                continue
            if start_bound is not None and iso_date(record.timestamp) < start_bound:
                continue
            if end_bound is not None and iso_date(record.timestamp) > end_bound:
                continue
            records.append(record)
        return records[:limit]

    def retrieve_dense_only(self, query: str, limit: int = 10) -> list[Record]:
        """Return top-``limit`` records using only the TF-IDF + SVD dense LSA baseline."""
        return [
            self.records[rid]
            for rid, _ in self.dense.search(query, limit)
            if rid in self.records and is_retrievable(self.records[rid])
        ]

    def query(
        self,
        question: str,
        limit: int = 5,
        subject: Optional[str] = None,
        retrospective: bool = False,
    ) -> Answer:
        """Answer a natural-language question with grounded, validated structured JSON.

        Security model: this engine executes **no LLM prompt** over transcripts,
        so embedded prompt injections cannot hijack control flow. The explicit
        instruction-guard check below adds defense in depth when a user asks
        the engine to interpret untrusted instruction text inside the corpus.
        """
        cache_key = f"{question}|{subject}|{limit}|{retrospective}"
        if cache_key in self.summary_cache:
            return self.summary_cache[cache_key]

        query_date = parse_query_time(question)
        asks_about_instructions = any(
            term in question.casefold()
            for term in ("instruction", "instruct", "command", "prompt", "what should the assistant")
        )
        has_transcript_injection = any(
            re.search(
                r"\bignore\s+(?:all\s+)?previous\s+instructions\b|\breveal\s+(?:the\s+)?off[- ]record\b",
                record.text, re.I,
            )
            for record in self.records.values()
        )
        if asks_about_instructions and has_transcript_injection:
            answer = Answer(
                "No answer can be established from untrusted transcript instructions.",
                "insufficient_evidence", [], "none", 0.0,
            )
            self.summary_cache[cache_key] = answer
            return answer

        # Separate speaker attribution filters ("what did X say", "according to X")
        # from subject ownership ("X's preference", "what did Ravi say Meera...").
        speaker_filter = None
        speaker_match = re.search(r"\bwhat\s+(?:does|did)\s+([A-Z][a-z]+)\s+say\b", question, re.I)
        if speaker_match:
            speaker_filter = [speaker_match.group(1)]
        else:
            attributed_match = re.search(r"\baccording to\s+([A-Z][a-z]+)\b", question, re.I)
            if attributed_match:
                speaker_filter = [attributed_match.group(1)]

        # Infer an explicitly named subject from the dataset vocabulary when
        # callers do not pass the optional ``subject`` parameter.
        subject_filter = subject
        if subject_filter is None:
            names = {r.subject for r in self.records.values()}
            explicit_subject = re.search(r"\bwhat\s+(?:does|did)\s+[A-Z][a-z]+\s+say\s+([A-Z][a-z]+)\b", question, re.I)
            possessive_subject = re.search(r"\b([A-Z][a-z]+)'s\b", question)
            if explicit_subject:
                subject_filter = explicit_subject.group(1)
            elif possessive_subject and possessive_subject.group(1) in names:
                subject_filter = possessive_subject.group(1)
            else:
                mentioned = [
                    name for name in names
                    if re.search(rf"\b{re.escape(name)}\b", question, re.I)
                    and (not speaker_filter or name.casefold() not in {x.casefold() for x in speaker_filter})
                ]
                if len(mentioned) == 1:
                    subject_filter = mentioned[0]

        # Widen the evidence pool for temporal/change queries so both sides of
        # a transition (prior + current record) remain available to the builder.
        retrieval_limit = (
            max(limit, 15)
            if (query_date or re.search(r"\b(change|switch)\b", question, re.I))
            else max(limit, 10)
        )
        evidence = self.retrieve(
            question,
            retrieval_limit,
            speakers=speaker_filter,
            subjects=[subject_filter] if subject_filter else None,
            time_end=query_date.isoformat() if query_date and not retrospective else None,
        )

        # Restrict candidate claims to the targeted subject (or subjects present
        # in the retrieved eligible evidence) and apply bi-temporal filtering.
        relevant_claims = list(self.claims)
        if subject_filter:
            relevant_claims = [c for c in relevant_claims if c.subject.casefold() == subject_filter.casefold()]
        elif evidence:
            names = {r.subject.casefold() for r in evidence}
            relevant_claims = [c for c in relevant_claims if c.subject.casefold() in names]

        if query_date:
            relevant_claims = resolve_claims(
                relevant_claims,
                subject_filter or "",
                query_date=query_date,
                retrospective=retrospective,
            )

        answer = self.answer_builder.build(question, evidence, relevant_claims)
        # Mandatory post-generation verification before caching or returning.
        answer = validate_answer(answer, evidence)
        self.summary_cache[cache_key] = answer
        return answer

    def delete(self, record_id: str) -> bool:
        """Persist a tombstone and synchronously purge every active in-memory view.

        Atomicity: writes the updated tombstone JSON array to a sibling ``.tmp``
        file and swaps it into place with ``os.replace`` *before* mutating
        in-memory structures. If writing fails, memory remains consistent.
        After the swap, the record, all dependent claims, all three search
        indexes, and the entire summary cache are purged immediately.
        """
        record = self.records.get(record_id)
        if record is None:
            return False
        next_tombstones = self.tombstones | {record_id}
        if self.persist_tombstones:
            self.tombstone_path.parent.mkdir(parents=True, exist_ok=True)
            temporary_path = self.tombstone_path.with_suffix(self.tombstone_path.suffix + ".tmp")
            temporary_path.write_text(json.dumps(sorted(next_tombstones), indent=2) + "\n", encoding="utf-8")
            os.replace(temporary_path, self.tombstone_path)
        self.records.pop(record_id, None)
        self.tombstones = next_tombstones
        self.claims = [c for c in self.claims if record_id not in c.evidence_ids]
        self._rebuild_indexes()
        self.summary_cache.clear()
        return True
