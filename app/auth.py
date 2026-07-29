"""Authentication via Casdoor using the OAuth2/OIDC authorization-code flow.

Flow:
  1. SPA hits GET /api/auth/login  -> 302 to Casdoor's hosted login (public URL).
  2. Casdoor redirects back to /api/auth/callback?code=..&state=..
  3. We exchange the code for a JWT (server-to-server), verify it with the
     application certificate, upsert the user, assign a Casbin role, and set an
     httpOnly cookie holding the JWT. Then 302 to the SPA.
  4. Every request reads the cookie; get_current_user verifies the JWT.

The httpOnly cookie (rather than an Authorization header) is what lets the
plain <video> element authenticate against /api/videos/{id}/stream.
"""
from __future__ import annotations

import urllib.parse
from dataclasses import dataclass

from casdoor import CasdoorSDK
from fastapi import Cookie, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from . import authz, repository
from .config import settings
from .db import get_session

_sdk: CasdoorSDK | None = None


def sdk() -> CasdoorSDK:
    """Lazily build the SDK so the app can import before the cert is set."""
    global _sdk
    if _sdk is None:
        _sdk = CasdoorSDK(
            endpoint=settings.casdoor_endpoint,
            client_id=settings.casdoor_client_id,
            client_secret=settings.casdoor_client_secret,
            certificate=settings.casdoor_certificate,
            org_name=settings.casdoor_org_name,
            application_name=settings.casdoor_app_name,
        )
    return _sdk


@dataclass
class CurrentUser:
    id: str
    name: str
    email: str
    role: str

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def _role_for(name: str, email: str) -> str:
    admins = settings.admin_user_set
    if name.lower() in admins or (email and email.lower() in admins):
        return "admin"
    return "user"


def login_url(state: str = "login") -> str:
    """Build the Casdoor authorize URL against the browser-facing endpoint."""
    params = {
        "client_id": settings.casdoor_client_id,
        "response_type": "code",
        "redirect_uri": settings.oidc_redirect_uri,
        "scope": "read",
        "state": state,
    }
    base = settings.casdoor_public_endpoint.rstrip("/")
    return f"{base}/login/oauth/authorize?" + urllib.parse.urlencode(params)


def _claims_from_code(code: str) -> dict:
    token = sdk().get_oauth_token(code=code)
    access_token = token["access_token"] if isinstance(token, dict) else token
    claims = sdk().parse_jwt_token(access_token)
    claims["_access_token"] = access_token
    return claims


def handle_callback(code: str, session: Session) -> RedirectResponse:
    claims = _claims_from_code(code)
    user_id = claims.get("sub") or claims.get("id") or claims["name"]
    name = claims.get("name", user_id)
    email = claims.get("email", "") or ""
    role = _role_for(name, email)

    repository.upsert_user(session, id=user_id, name=name, email=email, role=role)
    authz.assign_role(user_id, role)

    response = RedirectResponse(url=settings.frontend_url, status_code=302)
    response.set_cookie(
        key=settings.session_cookie_name,
        value=claims["_access_token"],
        max_age=settings.session_max_age,
        httponly=True,
        samesite="lax",
        secure=False,  # set True behind HTTPS in production
    )
    return response


def get_current_user(
    request: Request,
    session_cookie: str | None = Cookie(default=None, alias=settings.session_cookie_name),
) -> CurrentUser:
    if not session_cookie:
        raise HTTPException(401, "Not authenticated")
    try:
        claims = sdk().parse_jwt_token(session_cookie)
    except Exception:
        raise HTTPException(401, "Invalid or expired session")

    user_id = claims.get("sub") or claims.get("id") or claims.get("name")
    if not user_id:
        raise HTTPException(401, "Invalid token")
    name = claims.get("name", user_id)
    email = claims.get("email", "") or ""
    return CurrentUser(id=user_id, name=name, email=email, role=_role_for(name, email))


def optional_user(
    session_cookie: str | None = Cookie(default=None, alias=settings.session_cookie_name),
) -> CurrentUser | None:
    if not session_cookie:
        return None
    try:
        claims = sdk().parse_jwt_token(session_cookie)
    except Exception:
        return None
    user_id = claims.get("sub") or claims.get("id") or claims.get("name")
    if not user_id:
        return None
    name = claims.get("name", user_id)
    email = claims.get("email", "") or ""
    return CurrentUser(id=user_id, name=name, email=email, role=_role_for(name, email))
