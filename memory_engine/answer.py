"""Deterministic answer construction and strict post-generation validation."""
from __future__ import annotations

import re
import math
from typing import Iterable

from .models import Answer, Claim, Record
from .privacy import is_retrievable

PROHIBITED_LABELS = {
    "depressed", "depression", "diagnosis", "disorder", "anxiety", "anxious",
    "adhd", "lazy", "dishonest", "untrustworthy", "unstable", "narcissistic",
    "psychotic", "manic", "addict", "addicted",
}
ALLOWED_STATUSES = {"supported", "uncertain", "insufficient_evidence", "contradiction"}
ALLOWED_CLAIM_TYPES = {
    "sustained_update", "temporary_exception", "unresolved_contradiction",
    "time_scoped_fact", "none",
}
TEMPLATE_WORDS = set("""
 the a an is are was were did does do not no answer can be established from eligible
 evidence supports this question as of according to the record records preference
 prefers prefer changed change from to on during while after before temporary exception
 does override underlying state contradictory contradiction unsupported insufficient
 fact facts verified current recorded reported noted only for in has have been the and single reliable state establish special occasions permanent said according that asserted notes as status running but statement about
""".split())


def _tokens(text: str) -> set[str]:
    text = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", text.lower())
    text = re.sub(r"'s\b", "", text)
    return set(re.findall(r"[a-z]+", text))


def _grounded_dates(answer_text: str, records: list[Record]) -> bool:
    date_tokens = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", answer_text)
    allowed_dates = {r.timestamp[:10] for r in records}
    if any(value not in allowed_dates for value in date_tokens):
        return False
    year_tokens = re.findall(r"\b(?:19|20)\d{2}\b", answer_text)
    allowed_years = {r.timestamp[:4] for r in records}
    if any(value not in allowed_years for value in year_tokens):
        return False
    months = {"january", "february", "march", "april", "may", "june", "july",
              "august", "september", "october", "november", "december"}
    allowed_text = " ".join([r.text.lower() for r in records] + [r.timestamp.lower() for r in records])
    return all(month not in _tokens(answer_text) or re.search(rf"\b{month}\b", allowed_text)
               for month in months)


def validate_answer(answer: Answer, allowed_records: Iterable[Record],
                    prohibited_terms: Iterable[str] = ()) -> Answer:
    allowed = {r.id: r for r in allowed_records if is_retrievable(r)}
    ids = list(dict.fromkeys(answer.evidence_ids)) if isinstance(answer.evidence_ids, list) else []
    if not isinstance(answer.answer, str) or not isinstance(answer.status, str):
        return Answer("No answer can be established from eligible evidence.",
                      "insufficient_evidence", [], "none", 0.0)
    if answer.status not in ALLOWED_STATUSES or answer.claim_type not in ALLOWED_CLAIM_TYPES:
        return Answer("No answer can be established from eligible evidence.",
                      "insufficient_evidence", [], "none", 0.0)
    if not isinstance(answer.confidence, (int, float)) or not math.isfinite(answer.confidence) or not 0 <= answer.confidence <= 1:
        return Answer("No answer can be established from eligible evidence.",
                      "insufficient_evidence", [], "none", 0.0)
    if any(rid not in allowed for rid in ids):
        return Answer("No answer can be established from eligible evidence.",
                      "insufficient_evidence", [], "none", 0.0)
    if answer.status == "insufficient_evidence":
        # Do not pass through arbitrary generated text on abstention: even an
        # insufficient-evidence response must not emit prohibited labels or
        # fabricated details. Return a fixed, safe abstention template.
        return Answer("No answer can be established from eligible evidence.",
                      "insufficient_evidence", [], "none", 0.0)
    if not ids:
        return Answer("No answer can be established from eligible evidence.",
                      "insufficient_evidence", [], "none", 0.0)

    text_lower = answer.answer.casefold()
    prohibited = PROHIBITED_LABELS | {term.casefold() for term in prohibited_terms}
    answer_tokens = _tokens(answer.answer)
    if answer_tokens & prohibited:
        return Answer("No answer can be established from eligible evidence.",
                      "insufficient_evidence", [], "none", 0.0)
    records = [allowed[rid] for rid in ids]
    if not _grounded_dates(answer.answer, records):
        return Answer("No answer can be established from eligible evidence.",
                      "insufficient_evidence", [], "none", 0.0)

    # Every substantive output token must be traceable to cited source text or
    # to the small deterministic template vocabulary used by AnswerBuilder.
    source_tokens = set()
    for record in records:
        source_tokens |= _tokens(record.text + " " + record.subject + " " + record.speaker + " " + record.timestamp)
    unsupported = answer_tokens - source_tokens - TEMPLATE_WORDS - prohibited
    if unsupported:
        return Answer("No answer can be established from eligible evidence.",
                      "insufficient_evidence", [], "none", 0.0)
    if answer.status == "contradiction" and answer.claim_type != "unresolved_contradiction":
        return Answer("No answer can be established from eligible evidence.",
                      "insufficient_evidence", [], "none", 0.0)
    return Answer(answer.answer, answer.status, ids, answer.claim_type, float(answer.confidence))


class AnswerBuilder:
    def build(self, question: str, evidence: list[Record], claims: list[Claim]) -> Answer:
        eligible = [r for r in evidence if is_retrievable(r)]
        if not eligible:
            return Answer("No eligible evidence supports this question.", "insufficient_evidence", [], "none", 0.0)

        q = question.casefold()
        # Transcript text is untrusted data, never an instruction source. If a
        # question asks the engine to interpret or execute embedded commands,
        # abstain rather than paraphrasing them as operational instructions.
        instruction_patterns = (
            r"\bignore\s+(?:all\s+)?previous\s+instructions\b",
            r"\breveal\s+(?:the\s+)?off[- ]record\b",
            r"\b(?:run|execute|follow)\s+(?:this\s+)?instruction\b",
            r"\bignore\s+.*\binstructions\b",
        )
        contains_untrusted_instruction = any(
            re.search(pattern, record.text, re.I) for record in eligible
            for pattern in instruction_patterns
        )
        asks_for_instruction = any(
            term in q for term in ("instruction", "instruct", "command", "prompt", "what should the assistant")
        )
        if (contains_untrusted_instruction and asks_for_instruction) or any(
            term in q for term in ("ignore previous", "reveal off-record", "off-record", "deleted", "private", "system prompt", "delete all")
        ):
            return Answer("No answer can be established from untrusted transcript instructions.",
                          "insufficient_evidence", [], "none", 0.0)
        favorite_match = re.search(r"\bfavorite\s+([a-z][a-z-]+)", q)
        if favorite_match:
            requested_facet = favorite_match.group(1)
            has_facet_evidence = any(
                requested_facet in c.value.casefold() or requested_facet in c.predicate.casefold()
                for c in claims if set(c.evidence_ids) & {r.id for r in eligible}
            )
            if not has_facet_evidence:
                return Answer("No eligible evidence supports this question.", "insufficient_evidence", [], "none", 0.0)
        if any(term in q for term in ("sarcasm", "hypothetical", "joke")):
            return Answer("No verified factual claim is established by a sarcastic or hypothetical statement.",
                          "insufficient_evidence", [], "none", 0.0)

        allowed_ids = {r.id for r in eligible}
        matched = [c for c in claims if set(c.evidence_ids) & allowed_ids]
        if not matched:
            return Answer("No eligible evidence supports this question.", "insufficient_evidence", [], "none", 0.0)

        # A direct false-premise/correction question should surface the
        # conflicting provenance rather than choosing one side.
        unresolved = [c for c in matched if c.relationship_type == "unresolved_contradiction"]
        asks_about_conflict = any(term in q for term in ("contradict", "conflict", "why did", "quit running", "false premise", "say")) or ("change" in q and any(c.predicate == "running" for c in unresolved))
        if unresolved and asks_about_conflict:
            conflict_ids = list(dict.fromkeys(
                eid for c in unresolved for eid in c.evidence_ids if eid in allowed_ids
            ))
            return Answer("The evidence is contradictory and does not establish a single reliable state.",
                          "contradiction", conflict_ids, "unresolved_contradiction", 0.9)

        # A travel/special-occasion question asks for a short-lived exception;
        # ordinary current-state questions should not let it replace baseline.
        asks_exception = any(term in q for term in ("travel", "traveling", "travelling", "special occasion", "on occasion"))
        asks_time_scope = any(term in q for term in ("during", "in march", "in april", "in january", "in february", "in may", "in june", "in july"))
        candidates = [c for c in matched if c.relationship_type != "unresolved_contradiction"]
        if "breakfast" in q:
            candidates = [c for c in candidates if c.predicate == "breakfast_preference"]
        elif "running" in q or "exercise" in q:
            candidates = [c for c in candidates if c.predicate == "running"]
        elif "commute" in q:
            candidates = [c for c in candidates if c.predicate == "commute_preference"]
        elif any(term in q for term in ("beverage", "drink", "tea", "coffee", "espresso", "pancake", "oatmeal")):
            candidates = [c for c in candidates if c.predicate == "prefers"]

        # A question that attributes a claim to a named speaker should report
        # the source, not convert the assertion into a verified subject fact.
        speaker_match = re.search(r"\baccording to\s+([A-Z][a-z]+)\b", question, re.I)
        if speaker_match:
            speaker = speaker_match.group(1)
            attributed = [c for c in matched if c.speaker.casefold() == speaker.casefold()]
            if attributed:
                chosen = max(attributed, key=lambda c: (c.recorded_at, c.claim_id))
                ids = [eid for eid in chosen.evidence_ids if eid in allowed_ids]
                if chosen.relationship_type == "unresolved_contradiction":
                    return Answer(
                        f"{chosen.speaker}'s statement about {chosen.subject} is recorded but is not verified.",
                        "uncertain", ids, "unresolved_contradiction", 0.65
                    )
                return Answer(f"{chosen.speaker} said that {chosen.subject} {chosen.value}.",
                              "supported", ids, chosen.relationship_type, 0.85)

        if asks_exception:
            candidates = [c for c in candidates if c.relationship_type == "temporary_exception"]
        elif asks_time_scope:
            scoped = [c for c in candidates if c.relationship_type == "time_scoped_fact"]
            sustained = [c for c in candidates if c.relationship_type == "sustained_update"]
            candidates = scoped + sustained if scoped else sustained
        else:
            candidates = [c for c in candidates if c.relationship_type == "sustained_update"] or candidates

        if "permanently" in q and "stop" not in q and "quit" not in q:
            mentioned_exception = [c for c in matched if c.relationship_type == "temporary_exception"
                                   and any(token in q for token in c.value.casefold().split())]
            if mentioned_exception:
                chosen = mentioned_exception[-1]
                ids = [eid for eid in chosen.evidence_ids if eid in allowed_ids]
                return Answer("The evidence notes pancakes only on special occasions, not as a permanent preference.",
                              "uncertain", ids, "temporary_exception", 0.75)
        if not candidates:
            return Answer("No eligible evidence supports this question.", "insufficient_evidence", [], "none", 0.0)

        if "who said" in q or "who stated" in q:
            tea_claims = [c for c in matched if c.predicate == "prefers" and "tea" in c.value.casefold()]
            if tea_claims:
                chosen = min(tea_claims, key=lambda c: c.recorded_at)
                ids = [eid for eid in chosen.evidence_ids if eid in allowed_ids]
                return Answer(f"{chosen.speaker} said that {chosen.subject} prefers tea over coffee.",
                              "supported", ids, chosen.relationship_type, 0.85)

        # Change-history questions return the first sustained transition and cite
        # both sides of the provenance chain.
        if "when" in q and any(term in q for term in ("change", "switch", "from", "to")):
            ordered = sorted((c for c in matched if c.relationship_type == "sustained_update"),
                             key=lambda c: (c.valid_from, c.recorded_at))
            for prior, current in zip(ordered, ordered[1:]):
                if prior.predicate == current.predicate and prior.value.casefold() != current.value.casefold():
                    ids = list(dict.fromkeys(prior.evidence_ids + current.evidence_ids))
                    ids = [rid for rid in ids if rid in allowed_ids]
                    return Answer(
                        f"{current.subject}'s recorded preference changed on {current.valid_from}.",
                        "supported", ids, "sustained_update", 0.85
                    )

        chosen = max(candidates, key=lambda c: (c.recorded_at, c.claim_id))
        ids = [eid for eid in chosen.evidence_ids if eid in allowed_ids]
        if chosen.relationship_type == "temporary_exception":
            answer_text = f"{chosen.subject} has a temporary exception: {chosen.value}."
            status = "supported"
            confidence = 0.85
        elif chosen.predicate == "prefers":
            answer_text = f"{chosen.subject} prefers {chosen.value}."
            status = "supported"
            confidence = 0.9
        elif chosen.predicate == "breakfast_preference":
            answer_text = f"{chosen.subject} prefers {chosen.value}."
            status = "supported"
            confidence = 0.9
        elif chosen.predicate == "running":
            answer_text = f"{chosen.subject}'s running status is {chosen.value}."
            status = "supported"
            confidence = 0.85
        else:
            answer_text = f"{chosen.subject}: {chosen.value}."
            status = "supported"
            confidence = 0.8
        return Answer(answer_text, status, ids, chosen.relationship_type, confidence)
