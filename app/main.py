"""FastAPI app: authenticated, authorized video upload + chunked streaming.

Pipeline unchanged at the storage layer (presigned PUT upload, Range streaming
from S3), now wrapped with Casdoor auth + Casbin authorization + mock payments.
"""
from __future__ import annotations

import re
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import auth, authz, repository, s3
from .admin import mount_admin
from .auth import CurrentUser, get_current_user
from .config import settings
from .db import get_session, init_db

_RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    s3.ensure_bucket()
    authz.seed_base_policies()
    yield


app = FastAPI(title="S3 Video Streaming Demo", lifespan=lifespan)
mount_admin(app)


# --------------------------------------------------------------------------- #
# Auth routes
# --------------------------------------------------------------------------- #
@app.get("/api/auth/login", name="auth_login")
def auth_login():
    return RedirectResponse(auth.login_url(), status_code=302)


@app.get("/api/auth/callback")
def auth_callback(code: str, session: Session = Depends(get_session)):
    return auth.handle_callback(code, session)


@app.get("/api/auth/me")
def auth_me(user: CurrentUser = Depends(get_current_user)):
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role}


@app.get("/api/auth/logout")
def auth_logout():
    # GET because the SPA triggers logout via a full-page browser navigation.
    resp = RedirectResponse(url=settings.frontend_url, status_code=302)
    resp.delete_cookie(settings.session_cookie_name)
    return resp


# --------------------------------------------------------------------------- #
# Video models
# --------------------------------------------------------------------------- #
class CreateVideoRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    filename: str = Field(..., min_length=1)
    content_type: str = Field(default="video/mp4")
    size: int = Field(default=0, ge=0)
    price_cents: int = Field(default=0, ge=0)


class CreateVideoResponse(BaseModel):
    video_id: str
    upload_url: str
    key: str


# --------------------------------------------------------------------------- #
# Video routes
# --------------------------------------------------------------------------- #
@app.post("/api/videos", response_model=CreateVideoResponse)
def create_video(
    req: CreateVideoRequest,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    if not authz.can(user.id, "videos", "create"):
        raise HTTPException(403, "You are not allowed to upload videos")
    if req.size and req.size > settings.max_upload_bytes:
        raise HTTPException(413, f"File exceeds max upload size of {settings.max_upload_bytes} bytes")
    if not req.content_type.startswith("video/"):
        raise HTTPException(400, "content_type must be a video/* MIME type")

    video_id = uuid.uuid4().hex
    key = f"videos/{video_id}/{req.filename}"
    repository.create_video(
        session,
        id=video_id,
        title=req.title,
        key=key,
        content_type=req.content_type,
        size=req.size,
        price_cents=req.price_cents,
        owner_id=user.id,
    )
    upload_url = s3.presign_put(key, req.content_type)
    return CreateVideoResponse(video_id=video_id, upload_url=upload_url, key=key)


@app.post("/api/videos/{video_id}/complete")
def complete_upload(
    video_id: str,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    video = repository.get_video(session, video_id)
    if not video:
        raise HTTPException(404, "Video not found")
    if video.owner_id != user.id and not user.is_admin:
        raise HTTPException(403, "Not your video")

    head = s3.head_object(video.key)
    if head is None:
        raise HTTPException(400, "Upload not found in storage; did the PUT succeed?")

    repository.mark_ready(session, video_id, int(head.get("ContentLength", 0)))
    # Owner watches their own upload for free.
    authz.grant_watch(video.owner_id, video_id)
    return {"status": "ready", "video_id": video_id}


@app.get("/api/videos")
def list_videos(
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    out = []
    for v in repository.list_ready(session):
        owned = v.owner_id == user.id
        can_watch = owned or user.is_admin or authz.can_watch(user.id, v.id)
        out.append(
            {
                "id": v.id,
                "title": v.title,
                "size": v.size,
                "content_type": v.content_type,
                "price_cents": v.price_cents,
                "owner_id": v.owner_id,
                "owned": owned,
                "can_watch": can_watch,
                "created_at": v.created_at,
            }
        )
    return out


@app.get("/api/videos/{video_id}/play-url")
def play_url(
    video_id: str,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    video = _authorized_ready_video(video_id, user, session)
    return {"url": s3.presign_get(video.key)}


@app.get("/api/videos/{video_id}/stream")
def stream_video(
    video_id: str,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Range-aware chunked streaming, gated by the 'watch' permission."""
    video = _authorized_ready_video(video_id, user, session)

    head = s3.head_object(video.key)
    if head is None:
        raise HTTPException(404, "Object missing from storage")
    total = int(head["ContentLength"])
    content_type = head.get("ContentType", video.content_type)

    range_header = request.headers.get("range")
    if range_header:
        match = _RANGE_RE.fullmatch(range_header.strip())
        if not match:
            raise HTTPException(416, "Invalid Range header")
        start_s, end_s = match.groups()
        start = int(start_s) if start_s else 0
        end = int(end_s) if end_s else total - 1
        end = min(end, total - 1)
        if start > end or start >= total:
            raise HTTPException(
                416, "Requested range not satisfiable", headers={"Content-Range": f"bytes */{total}"}
            )
        status_code = 206
    else:
        start, end = 0, total - 1
        status_code = 200

    length = end - start + 1
    s3_response = s3.get_range(video.key, start, end)
    body = s3_response["Body"]

    def iter_chunks():
        try:
            while True:
                chunk = body.read(settings.stream_chunk_size)
                if not chunk:
                    break
                yield chunk
        finally:
            body.close()

    headers = {
        "Content-Length": str(length),
        "Accept-Ranges": "bytes",
        "Content-Range": f"bytes {start}-{end}/{total}",
        "Cache-Control": "no-cache",
    }
    return StreamingResponse(iter_chunks(), status_code=status_code, media_type=content_type, headers=headers)


# --------------------------------------------------------------------------- #
# Mock payment
# --------------------------------------------------------------------------- #
@app.post("/api/videos/{video_id}/purchase")
def purchase_video(
    video_id: str,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """MOCK payment: no real card is processed. On 'success' we grant watch."""
    video = repository.get_video(session, video_id)
    if not video or video.status != "ready":
        raise HTTPException(404, "Video not available")

    if video.owner_id == user.id or user.is_admin or authz.can_watch(user.id, video_id):
        return {"status": "already_owned", "video_id": video_id}

    repository.record_payment(session, user.id, video_id, video.price_cents)
    authz.grant_watch(user.id, video_id)
    return {"status": "paid", "video_id": video_id, "amount_cents": video.price_cents}


@app.get("/api/health")
def health():
    return {"status": "ok"}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _authorized_ready_video(video_id: str, user: CurrentUser, session: Session):
    video = repository.get_video(session, video_id)
    if not video or video.status != "ready":
        raise HTTPException(404, "Video not ready")
    if video.owner_id != user.id and not user.is_admin and not authz.can_watch(user.id, video_id):
        raise HTTPException(403, "You have not purchased this video")
    return video
