"""ORM models: users (mirrored from Casdoor), videos and payments.

Video bytes live in S3; only metadata lives here. Casbin's ``casbin_rule``
table is created separately by the Casbin SQLAlchemy adapter in the same DB.
"""
from __future__ import annotations

import time

from sqlalchemy import BigInteger, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _now() -> float:
    return time.time()


class User(Base):
    __tablename__ = "users"

    # Casdoor subject / user id.
    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(255), default="")
    # Cached role for admin display; authoritative checks go through Casbin.
    role: Mapped[str] = mapped_column(String(32), default="user")
    created_at: Mapped[float] = mapped_column(Float, default=_now)

    videos: Mapped[list["Video"]] = relationship(back_populates="owner")

    def __str__(self) -> str:  # nice label in sqladmin
        return f"{self.name} ({self.email or self.id})"


class Video(Base):
    __tablename__ = "videos"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    key: Mapped[str] = mapped_column(String(512), nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), default="video/mp4")
    size: Mapped[int] = mapped_column(BigInteger, default=0)
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending | ready
    price_cents: Mapped[int] = mapped_column(Integer, default=0)
    owner_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[float] = mapped_column(Float, default=_now)

    owner: Mapped["User | None"] = relationship(back_populates="videos")

    def __str__(self) -> str:
        return self.title


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id"), nullable=False)
    amount_cents: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="success")
    created_at: Mapped[float] = mapped_column(Float, default=_now)

    def __str__(self) -> str:
        return f"{self.id} ({self.status})"
