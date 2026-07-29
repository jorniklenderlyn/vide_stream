#!/usr/bin/env python3
"""Idempotently provision Casdoor for the video app via its REST API.

Auto-loading init_data.json proved unreliable across Casdoor builds (silent, and
logs are suppressed by showSql=false). Instead we log in as the built-in admin
and create our org / cert / application / users, cloning the built-in objects as
templates so every required field is present. Safe to run repeatedly.

Runs as a one-shot container (see docker-compose `casdoor-init`).
"""
from __future__ import annotations

import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.request

CASDOOR = os.environ.get("CASDOOR_URL", "http://casdoor:8000").rstrip("/")
CERT_PATH = os.environ.get("CERT_PATH", "/certs/cert.pem")
KEY_PATH = os.environ.get("KEY_PATH", "/certs/key.pem")

ADMIN_USER = os.environ.get("CASDOOR_ADMIN_USER", "admin")
ADMIN_PASS = os.environ.get("CASDOOR_ADMIN_PASS", "123")

ORG = "video-org"
APP = "video-app"
CERT = "video-cert"
CLIENT_ID = os.environ.get("CLIENT_ID", "video-app-client")
CLIENT_SECRET = os.environ.get("CLIENT_SECRET", "video-app-secret")
REDIRECT_URI = os.environ.get("REDIRECT_URI", "http://localhost:8080/api/auth/callback")

opener = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
)


def call(method: str, path: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(CASDOOR + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    with opener.open(req, timeout=15) as resp:
        raw = resp.read().decode()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"status": "error", "msg": raw[:200]}


def wait_ready() -> None:
    for _ in range(60):
        try:
            urllib.request.urlopen(CASDOOR + "/api/get-account", timeout=5)
            return
        except urllib.error.HTTPError:
            return  # server is up (401/403 still means reachable)
        except Exception:
            time.sleep(2)
    print("Casdoor did not become ready in time", file=sys.stderr)
    sys.exit(1)


def login() -> None:
    resp = call(
        "POST",
        "/api/login",
        {
            "application": "app-built-in",
            "organization": "built-in",
            "username": ADMIN_USER,
            "password": ADMIN_PASS,
            "autoSignin": True,
            "type": "login",
            "signinMethod": "Password",
        },
    )
    if resp.get("status") != "ok":
        print("Admin login failed:", resp, file=sys.stderr)
        sys.exit(1)
    print("Logged in as built-in admin.")


def get(path: str):
    resp = call("GET", path)
    return resp.get("data")


def add(kind: str, obj: dict) -> None:
    resp = call("POST", f"/api/add-{kind}", obj)
    print(f"  add-{kind} {obj.get('name')}: status={resp.get('status')} msg={resp.get('msg') or ''}")


def ensure_org() -> None:
    if get(f"/api/get-organization?id=admin/{ORG}"):
        print(f"organization {ORG} already exists.")
        return
    tpl = get("/api/get-organization?id=admin/built-in")
    tpl.update(
        {
            "owner": "admin",
            "name": ORG,
            "displayName": "Video Org",
            "passwordType": "plain",
        }
    )
    add("organization", tpl)


def ensure_cert() -> None:
    if get(f"/api/get-cert?id=admin/{CERT}"):
        print(f"cert {CERT} already exists.")
        return
    cert_pem = open(CERT_PATH).read()
    key_pem = open(KEY_PATH).read()
    tpl = get("/api/get-cert?id=admin/cert-built-in")
    tpl.update(
        {
            "owner": "admin",
            "name": CERT,
            "displayName": "Video Cert",
            "certificate": cert_pem,
            "privateKey": key_pem,
        }
    )
    add("cert", tpl)


def ensure_app() -> None:
    if get(f"/api/get-application?id=admin/{APP}"):
        print(f"application {APP} already exists.")
        return
    tpl = get("/api/get-application?id=admin/app-built-in")
    tpl.update(
        {
            "owner": "admin",
            "name": APP,
            "displayName": "Video App",
            "organization": ORG,
            "cert": CERT,
            "clientId": CLIENT_ID,
            "clientSecret": CLIENT_SECRET,
            "redirectUris": [REDIRECT_URI],
            "enablePassword": True,
            "enableSignUp": True,
            "tokenFormat": "JWT",
            "grantTypes": ["authorization_code", "refresh_token"],
        }
    )
    add("application", tpl)


def ensure_user(name: str, email: str, is_admin: bool) -> None:
    if get(f"/api/get-user?id={ORG}/{name}"):
        print(f"user {name} already exists.")
        return
    tpl = get("/api/get-user?id=built-in/admin")
    tpl.update(
        {
            "owner": ORG,
            "name": name,
            "displayName": name.capitalize(),
            "email": email,
            "password": "password",
            # Store/compare the password as plaintext (matches org passwordType);
            # the template clones bcrypt, which would reject our plaintext value.
            "passwordType": "plain",
            "isAdmin": is_admin,
            "isForbidden": False,
            "signupApplication": APP,
            "id": f"{ORG}-{name}",
            # Clear fields that carry uniqueness constraints from the template.
            "phone": "",
            "countryCode": "",
            "webauthnCredentials": [],
            "preferredMfaType": "",
            "totpSecret": "",
            "recoveryCodes": [],
        }
    )
    add("user", tpl)


def main() -> None:
    wait_ready()
    login()
    ensure_org()
    ensure_cert()
    ensure_app()
    ensure_user("admin", "admin@example.com", True)
    ensure_user("alice", "alice@example.com", False)
    ensure_user("bob", "bob@example.com", False)
    print("Provisioning complete.")


if __name__ == "__main__":
    main()
