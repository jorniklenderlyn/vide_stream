"""Application configuration, loaded from environment variables / .env.

The whole point of this file is that the *same* code talks to either a local
MinIO/LocalStack container or a real AWS S3 bucket. You switch between them by
changing environment variables only — never the code.
"""
from __future__ import annotations

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- S3 / storage -------------------------------------------------------
    # For local dev this points at MinIO. For real AWS S3, leave it empty
    # (S3_ENDPOINT_URL=) so boto3 uses the default AWS endpoints.
    s3_endpoint_url: str | None = "http://minio:9000"
    # Public endpoint the *browser* should use for presigned URLs. Inside
    # docker the app reaches MinIO at http://minio:9000, but the browser on the
    # host must use http://localhost:9000. For real AWS leave this empty.
    s3_public_endpoint_url: str | None = "http://localhost:9000"
    s3_region: str = "us-east-1"
    s3_bucket: str = "videos"
    aws_access_key_id: str = "minioadmin"
    aws_secret_access_key: str = "minioadmin"
    # MinIO needs path-style addressing (http://host/bucket/key). Real AWS S3
    # works with either; virtual-host style (auto) is the modern default there.
    s3_force_path_style: bool = True

    # --- behaviour ----------------------------------------------------------
    presigned_url_expiry: int = 3600           # seconds
    max_upload_bytes: int = 5 * 1024 * 1024 * 1024   # 5 GiB
    stream_chunk_size: int = 1024 * 1024       # 1 MiB per streamed chunk

    # --- database -----------------------------------------------------------
    # Postgres, shared by the app metadata, payments, users and Casbin policies.
    database_url: str = "postgresql+psycopg://videoapp:videoapp@postgres:5432/videoapp"

    # --- Casdoor (authentication) ------------------------------------------
    # `endpoint` is how the *app* reaches Casdoor (server-to-server, token
    # exchange + cert). `public_endpoint` is where the *browser* is redirected
    # for the login page (through nginx at the single public origin).
    casdoor_endpoint: str = "http://casdoor:8000"
    casdoor_public_endpoint: str = "http://localhost:8000"
    casdoor_client_id: str = "video-app-client"
    casdoor_client_secret: str = "video-app-secret"
    casdoor_org_name: str = "video-org"
    casdoor_app_name: str = "video-app"
    # PEM public certificate of the Casdoor application used to verify JWTs.
    # Must match the cert seeded into Casdoor via init_data.json. If empty,
    # it is read from `casdoor_cert_path` (mounted into the container).
    casdoor_cert: str = ""
    casdoor_cert_path: str = "/certs/cert.pem"
    # Where Casdoor redirects back after login (must match init_data.json).
    oidc_redirect_uri: str = "http://localhost:8080/api/auth/callback"
    # Where to send the browser once our backend has established a session.
    frontend_url: str = "http://localhost:8080/"

    # --- session / auth cookie ---------------------------------------------
    session_cookie_name: str = "vs_session"
    session_secret: str = "change-me-in-production"
    session_max_age: int = 60 * 60 * 8          # 8 hours
    # Comma-separated usernames/emails that should be granted the admin role.
    admin_users: str = "admin"

    @field_validator(
        "s3_endpoint_url",
        "s3_public_endpoint_url",
        "aws_access_key_id",
        "aws_secret_access_key",
        mode="before",
    )
    @classmethod
    def _empty_string_is_none(cls, v):
        # An empty env var (e.g. S3_ENDPOINT_URL=) should mean "unset" so that
        # boto3 falls back to real AWS defaults.
        if isinstance(v, str) and v.strip() == "":
            return None
        return v

    @property
    def admin_user_set(self) -> set[str]:
        return {u.strip().lower() for u in self.admin_users.split(",") if u.strip()}

    @property
    def casdoor_certificate(self) -> str:
        """The verifying cert PEM, inline or loaded from disk."""
        if self.casdoor_cert.strip():
            return self.casdoor_cert
        try:
            with open(self.casdoor_cert_path) as fh:
                return fh.read()
        except OSError:
            return ""


settings = Settings()
