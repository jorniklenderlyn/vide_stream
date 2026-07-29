"""Session-based data access helpers (replaces the old raw-sqlite storage.py)."""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Payment, User, Video


# --- users -----------------------------------------------------------------
def upsert_user(session: Session, *, id: str, name: str, email: str, role: str) -> User:
    user = session.get(User, id)
    if user is None:
        user = User(id=id, name=name, email=email, role=role)
        session.add(user)
    else:
        user.name = name
        user.email = email
        user.role = role
    session.commit()
    return user


# --- videos ----------------------------------------------------------------
def create_video(
    session: Session,
    *,
    id: str,
    title: str,
    key: str,
    content_type: str,
    size: int,
    price_cents: int,
    owner_id: str,
) -> Video:
    video = Video(
        id=id,
        title=title,
        key=key,
        content_type=content_type,
        size=size,
        status="pending",
        price_cents=price_cents,
        owner_id=owner_id,
    )
    session.add(video)
    session.commit()
    return video


def mark_ready(session: Session, video_id: str, size: int) -> None:
    video = session.get(Video, video_id)
    if video:
        video.status = "ready"
        video.size = size
        session.commit()


def get_video(session: Session, video_id: str) -> Video | None:
    return session.get(Video, video_id)


def list_ready(session: Session) -> list[Video]:
    stmt = select(Video).where(Video.status == "ready").order_by(Video.created_at.desc())
    return list(session.scalars(stmt))


# --- payments --------------------------------------------------------------
def has_paid(session: Session, user_id: str, video_id: str) -> bool:
    stmt = select(Payment).where(
        Payment.user_id == user_id,
        Payment.video_id == video_id,
        Payment.status == "success",
    )
    return session.scalars(stmt).first() is not None


def record_payment(session: Session, user_id: str, video_id: str, amount_cents: int) -> Payment:
    payment = Payment(
        id=uuid.uuid4().hex,
        user_id=user_id,
        video_id=video_id,
        amount_cents=amount_cents,
        status="success",
    )
    session.add(payment)
    session.commit()
    return payment
