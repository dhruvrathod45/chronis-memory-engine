"""In-memory Chronis engine with privacy-first indexing and mutation."""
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
from .temporal import resolve_claims, iso_date
from .answer import AnswerBuilder, validate_answer


def parse_query_time(query: str) -> Optional[datetime]:
    month_match = re.search(r"\b(20\d{2})-(0[1-9]|1[0-2])(?:-(0[1-9]|[12]\d|3[01]))?\b", query)
    if month_match:
        year, month, day = month_match.groups()
        resolved_day = int(day) if day else calendar.monthrange(int(year), int(month))[1]
        return datetime(int(year), int(month), resolved_day)
    months = {name.lower(): i for i, name in enumerate(calendar.month_name) if name}
    for name, number in months.items():
        if re.search(rf"\b{name}\b", query, re.I):
            year_match = re.search(r"\b20\d{2}\b", query)
            year = int(year_match.group()) if year_match else 2026
            day = calendar.monthrange(year, number)[1]
            return datetime(year, number, day)
    return None


class MemoryEngine:
    def __init__(self, dataset_path: str | Path, *,
                 tombstone_path: str | Path | None = None,
                 persist_tombstones: bool = True):
        self.dataset_path = Path(dataset_path)
        self.persist_tombstones = persist_tombstones
        self.tombstone_path = (Path(tombstone_path) if tombstone_path is not None
                               else self.dataset_path.with_name(self.dataset_path.stem + ".tombstones.json"))
        rows = load_jsonl(self.dataset_path)
        errors = validate_dataset(rows)
        if errors:
            raise ValueError("Invalid dataset: " + "; ".join(errors))
        self.tombstones: set[str] = set()
        if self.persist_tombstones and self.tombstone_path.exists():
            stored = json.loads(self.tombstone_path.read_text(encoding="utf-8"))
            if not isinstance(stored, list) or any(not isinstance(value, str) for value in stored):
                raise ValueError("Tombstone store must be a JSON array of record IDs")
            self.tombstones = set(stored)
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
        eligible = [r for r in self.records.values() if is_retrievable(r)]
        self.bm25 = BM25(eligible)
        self.dense = DenseBaseline(eligible)
        self.metadata = MetadataRetriever(eligible)

    def _eligible_records(self) -> list[Record]:
        return [r for r in self.records.values() if is_retrievable(r)]

    def retrieve(self, query: str, limit: int = 10,
                 speakers: Optional[list[str]] = None,
                 subjects: Optional[list[str]] = None,
                 time_start: Optional[str] = None,
                 time_end: Optional[str] = None) -> list[Record]:
        # Retrieve broadly, fuse three independent signals, then apply hard
        # metadata/time/consent constraints before returning candidates.
        candidate_limit = max(limit * 3, len(self.records))
        rankings = [
            self.bm25.search(query, candidate_limit),
            self.dense.search(query, candidate_limit),
            self.metadata.search(query, candidate_limit),
        ]
        ids = rrf(rankings)[:candidate_limit]
        allowed_speakers = {x.casefold() for x in speakers} if speakers else None
        allowed_subjects = {x.casefold() for x in subjects} if subjects else None
        records = []
        for rid in ids:
            record = self.records.get(rid)
            if record is None or not is_retrievable(record):
                continue
            if allowed_speakers is not None and record.speaker.casefold() not in allowed_speakers:
                continue
            if allowed_subjects is not None and record.subject.casefold() not in allowed_subjects:
                continue
            if time_start and iso_date(record.timestamp) < iso_date(time_start):
                continue
            if time_end and iso_date(record.timestamp) > iso_date(time_end):
                continue
            records.append(record)
        return records[:limit]

    def retrieve_dense_only(self, query: str, limit: int = 10) -> list[Record]:
        return [self.records[rid] for rid, _ in self.dense.search(query, limit)
                if rid in self.records and is_retrievable(self.records[rid])]

    def query(self, question: str, limit: int = 5, subject: Optional[str] = None,
              retrospective: bool = False) -> Answer:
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

        speaker_filter = None
        speaker_match = re.search(r"\bwhat\s+(?:does|did)\s+([A-Z][a-z]+)\s+say\b", question, re.I)
        if speaker_match:
            speaker_filter = [speaker_match.group(1)]
        else:
            attributed_match = re.search(r"\baccording to\s+([A-Z][a-z]+)\b", question, re.I)
            if attributed_match:
                speaker_filter = [attributed_match.group(1)]

        # Infer an explicitly named subject from the dataset vocabulary when
        # callers do not pass the optional subject parameter.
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
                mentioned = [name for name in names
                             if re.search(rf"\b{re.escape(name)}\b", question, re.I)
                             and (not speaker_filter or name.casefold() not in {x.casefold() for x in speaker_filter})]
                if len(mentioned) == 1:
                    subject_filter = mentioned[0]

        retrieval_limit = max(limit, 15) if (query_date or re.search(r"\b(change|switch)\b", question, re.I)) else max(limit, 10)
        evidence = self.retrieve(
            question, retrieval_limit,
            speakers=speaker_filter,
            subjects=[subject_filter] if subject_filter else None,
            time_end=query_date.isoformat() if query_date and not retrospective else None,
        )
        relevant_claims = list(self.claims)
        if subject_filter:
            relevant_claims = [c for c in relevant_claims if c.subject.casefold() == subject_filter.casefold()]
        elif evidence:
            names = {r.subject.casefold() for r in evidence}
            relevant_claims = [c for c in relevant_claims if c.subject.casefold() in names]

        if query_date:
            relevant_claims = resolve_claims(
                relevant_claims, subject_filter or "", query_date=query_date,
                retrospective=retrospective,
            )

        answer = self.answer_builder.build(question, evidence, relevant_claims)
        answer = validate_answer(answer, evidence)
        self.summary_cache[cache_key] = answer
        return answer

    def delete(self, record_id: str) -> bool:
        """Tombstone a memory and synchronously purge every active in-memory view."""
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
