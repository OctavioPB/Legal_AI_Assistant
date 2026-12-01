"""ADR-094: a lawyer reviews a stored answer, inside the product.

Three closed questions (does each claim say what its source says / does the cited law apply to the
facts / is anything important missing), each yes / partial / no, and an optional note. A review
belongs to its reviewer: one per (answer, reviewer), rewritten by them, visible as its conversation
is (RLS `message`).

`GET /reviews/mine` gives the caller their own reviews with what a golden case needs (the question
as asked, the session, the cited units, the grades). The lawyer downloads it and hands the file
over; the operator never reads the table (ADR-071). Every statement runs under the firm AND user
anchor (ADR-018).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection, text

from app.api.conversations import _own
from app.api.deps import PrincipalDep, StateDep
from app.db.session import tenant_transaction

router = APIRouter()

Grade = Literal["yes", "partial", "no"]


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    faithful: Grade
    applicable: Grade
    complete: Grade
    note: str = Field(default="", max_length=2000)


class Review(BaseModel):
    faithful: Grade
    applicable: Grade
    complete: Grade
    note: str
    updated_at: datetime


class ReviewState(BaseModel):
    """The caller's own review of one answer (None: not reviewed yet) and whether this answer is in
    the random sample the page asks to review (deterministic per answer, `review_sample_every`)."""

    review: Review | None
    invited: bool


def invited(request_id: uuid.UUID, every: int) -> bool:
    """1 answer in `every`, the same answers for every reviewer, so two lawyers of a matter can
    grade the same ones and their agreement can be measured (ADR-035)."""
    return int(request_id.hex[:8], 16) % every == 0


def _answer(conn: Connection, conv_id: uuid.UUID, request_id: uuid.UUID) -> None:
    """404 unless the conversation holds a delivered answer with that request (a refusal is not
    graded: it is the system's text, never the model's)."""
    hit = conn.execute(
        text(
            "SELECT 1 FROM messages WHERE conversation_id = :c AND request_id = :r "
            "AND role = 'assistant' AND status = 'answered' LIMIT 1"
        ),
        {"c": conv_id, "r": request_id},
    ).first()
    if hit is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "answer not found")


def _mine(
    conn: Connection, conv_id: uuid.UUID, request_id: uuid.UUID, user: uuid.UUID
) -> Review | None:
    row = conn.execute(
        text(
            "SELECT faithful, applicable, complete, coalesce(note, '') AS note, updated_at FROM "
            "answer_reviews "
            "WHERE conversation_id = :c AND request_id = :r AND reviewer_id = :u"
        ),
        {"c": conv_id, "r": request_id, "u": user},
    ).one_or_none()
    return Review(**row._mapping) if row else None


@router.get("/conversations/{conv_id}/reviews/{request_id}", response_model=ReviewState)
def get_review(
    conv_id: uuid.UUID, request_id: uuid.UUID, p: PrincipalDep, st: StateDep
) -> ReviewState:
    with tenant_transaction(st.engine, p.tenant_id, user_id=p.user_id) as conn:
        _own(conn, conv_id)
        _answer(conn, conv_id, request_id)
        mine = _mine(conn, conv_id, request_id, p.user_id)
    return ReviewState(review=mine, invited=invited(request_id, st.settings.review_sample_every))


@router.post("/conversations/{conv_id}/reviews/{request_id}", response_model=ReviewState)
def put_review(
    conv_id: uuid.UUID, request_id: uuid.UUID, body: ReviewIn, p: PrincipalDep, st: StateDep
) -> ReviewState:
    with tenant_transaction(st.engine, p.tenant_id, user_id=p.user_id) as conn:
        _own(conn, conv_id)
        _answer(conn, conv_id, request_id)
        conn.execute(
            text(
                "INSERT INTO answer_reviews (tenant_id, conversation_id, request_id, "
                "reviewer_id, faithful, "
                "applicable, complete, note) VALUES (:t, :c, :r, :u, :f, :a, :k, :n) "
                "ON CONFLICT (conversation_id, request_id, reviewer_id) DO UPDATE SET faithful = "
                ":f, "
                "applicable = :a, complete = :k, note = :n, updated_at = now()"
            ),
            {
                "t": p.tenant_id,
                "c": conv_id,
                "r": request_id,
                "u": p.user_id,
                "f": body.faithful,
                "a": body.applicable,
                "k": body.complete,
                "n": body.note.strip() or None,
            },
        )
        mine = _mine(conn, conv_id, request_id, p.user_id)
    return ReviewState(review=mine, invited=invited(request_id, st.settings.review_sample_every))


class ExportedReview(BaseModel):
    """One review as a golden-case candidate (evals/reviews.py reads this shape)."""

    request_id: uuid.UUID
    conversation_kind: str
    question: str
    answer: str
    cited: list[str]
    language: str
    jurisdiction: dict[str, str | None]
    persona: str
    include_historical: bool
    faithful: Grade
    applicable: Grade
    complete: Grade
    note: str
    reviewed_at: datetime


@router.get("/reviews/mine", response_model=list[ExportedReview])
def my_reviews(p: PrincipalDep, st: StateDep) -> list[ExportedReview]:
    """The caller's own reviews, newest first, with the question that was asked (the user turn just
    before the answer) and the session it was asked in. Only conversations RLS still shows."""
    with tenant_transaction(st.engine, p.tenant_id, user_id=p.user_id) as conn:
        rows = conn.execute(
            text(
                "SELECT r.request_id, c.kind, c.language, c.persona, c.include_historical, "
                "j.country, j.level, "
                "j.state_code, j.municipality, m.content AS answer, m.citations, m.seq, "
                "m.conversation_id, "
                "r.faithful, r.applicable, r.complete, coalesce(r.note, '') AS note, r.updated_at "
                "FROM answer_reviews r JOIN conversations c ON c.id = r.conversation_id "
                "JOIN jurisdictions j ON j.id = c.jurisdiction_id "
                "JOIN messages m ON m.conversation_id = r.conversation_id AND m.request_id = "
                "r.request_id "
                "AND m.role = 'assistant' WHERE r.reviewer_id = :u ORDER BY r.updated_at DESC, "
                "r.request_id"
            ),
            {"u": p.user_id},
        ).all()
        out: list[ExportedReview] = []
        for r in rows:
            question = conn.execute(
                text(
                    "SELECT content FROM messages WHERE conversation_id = :c AND role = 'user' "
                    "AND seq < :s "
                    "ORDER BY seq DESC LIMIT 1"
                ),
                {"c": r.conversation_id, "s": r.seq},
            ).scalar_one_or_none()
            out.append(
                ExportedReview(
                    request_id=r.request_id,
                    conversation_kind=r.kind,
                    question=question or "",
                    answer=r.answer,
                    cited=[c["cite_id"] for c in (r.citations or []) if "cite_id" in c],
                    language=r.language,
                    persona=r.persona,
                    include_historical=r.include_historical,
                    jurisdiction={
                        "country": r.country,
                        "level": r.level,
                        "state_code": r.state_code,
                        "municipality": r.municipality,
                    },
                    faithful=r.faithful,
                    applicable=r.applicable,
                    complete=r.complete,
                    note=r.note,
                    reviewed_at=r.updated_at,
                )
            )
    return out
