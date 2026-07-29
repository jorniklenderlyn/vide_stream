"""Casbin authorization: RBAC roles + per-video 'watch' permissions.

Policies are persisted in Postgres via the Casbin SQLAlchemy adapter (same DB
as the app), so grants survive restarts and are visible in sqladmin.

Object naming convention:
  * "videos"        -> the collection (create / list actions)
  * "video:<id>"    -> a single video (watch action)
"""
from __future__ import annotations

import os

import casbin
from casbin_sqlalchemy_adapter import Adapter

from .config import settings
from .db import engine

_MODEL_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "rbac_model.conf")

# The adapter reuses our existing engine and creates the casbin_rule table.
_adapter = Adapter(engine)
enforcer = casbin.Enforcer(_MODEL_PATH, _adapter)


def video_obj(video_id: str) -> str:
    return f"video:{video_id}"


def seed_base_policies() -> None:
    """Idempotently seed the role permissions."""
    enforcer.load_policy()
    base = [
        ("admin", "*", "*"),
        ("user", "videos", "create"),
        ("user", "videos", "list"),
    ]
    for sub, obj, act in base:
        if not enforcer.has_policy(sub, obj, act):
            enforcer.add_policy(sub, obj, act)


def assign_role(user_id: str, role: str) -> None:
    if not enforcer.has_grouping_policy(user_id, role):
        enforcer.add_grouping_policy(user_id, role)


def grant_watch(user_id: str, video_id: str) -> None:
    obj = video_obj(video_id)
    if not enforcer.has_policy(user_id, obj, "watch"):
        enforcer.add_policy(user_id, obj, "watch")


def can(user_id: str, obj: str, act: str) -> bool:
    return enforcer.enforce(user_id, obj, act)


def can_watch(user_id: str, video_id: str) -> bool:
    return enforcer.enforce(user_id, video_obj(video_id), "watch")
