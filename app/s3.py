"""Thin wrapper around boto3 for the operations this app needs.

Two clients are created:

* ``s3``          - used server-side (inside docker it reaches MinIO at the
                    internal endpoint).
* ``s3_public``   - used only to *generate presigned URLs* that the browser on
                    the host will open, so they must carry the public endpoint.

For real AWS S3 both endpoints are unset and the two clients are identical.
"""
from __future__ import annotations

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from .config import settings


def _build_client(endpoint_url: str | None):
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        region_name=settings.s3_region,
        aws_access_key_id=settings.aws_access_key_id,
        aws_secret_access_key=settings.aws_secret_access_key,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path" if settings.s3_force_path_style else "auto"},
            retries={"max_attempts": 3, "mode": "standard"},
        ),
    )


s3 = _build_client(settings.s3_endpoint_url)
# Fall back to the internal endpoint if no separate public one is configured
# (this is the normal case for real AWS S3).
s3_public = _build_client(settings.s3_public_endpoint_url or settings.s3_endpoint_url)


def ensure_bucket() -> None:
    """Create the bucket if it doesn't exist and set permissive CORS.

    Safe to call repeatedly (idempotent). CORS lets the browser PUT directly
    to the bucket via a presigned URL from a different origin (the app).
    """
    try:
        s3.head_bucket(Bucket=settings.s3_bucket)
    except ClientError:
        try:
            s3.create_bucket(Bucket=settings.s3_bucket)
        except ClientError as exc:
            # BucketAlreadyOwnedByYou / already exists races are fine.
            code = exc.response.get("Error", {}).get("Code", "")
            if code not in ("BucketAlreadyOwnedByYou", "BucketAlreadyExists"):
                raise

    try:
        s3.put_bucket_cors(
            Bucket=settings.s3_bucket,
            CORSConfiguration={
                "CORSRules": [
                    {
                        "AllowedHeaders": ["*"],
                        "AllowedMethods": ["GET", "PUT", "HEAD"],
                        "AllowedOrigins": ["*"],
                        "ExposeHeaders": ["ETag", "Content-Range", "Content-Length"],
                        "MaxAgeSeconds": 3000,
                    }
                ]
            },
        )
    except ClientError:
        # Some backends restrict CORS config; MinIO allows all origins by
        # default anyway, so this is best-effort.
        pass


def presign_put(key: str, content_type: str) -> str:
    """Presigned URL the browser uses to upload a file straight into S3."""
    return s3_public.generate_presigned_url(
        "put_object",
        Params={
            "Bucket": settings.s3_bucket,
            "Key": key,
            "ContentType": content_type,
        },
        ExpiresIn=settings.presigned_url_expiry,
    )


def presign_get(key: str) -> str:
    """Presigned URL for direct (offload-the-server) playback from S3."""
    return s3_public.generate_presigned_url(
        "get_object",
        Params={"Bucket": settings.s3_bucket, "Key": key},
        ExpiresIn=settings.presigned_url_expiry,
    )


def head_object(key: str) -> dict | None:
    try:
        return s3.head_object(Bucket=settings.s3_bucket, Key=key)
    except ClientError:
        return None


def get_range(key: str, start: int, end: int):
    """Return an S3 GetObject response for the byte range [start, end]."""
    return s3.get_object(
        Bucket=settings.s3_bucket,
        Key=key,
        Range=f"bytes={start}-{end}",
    )
