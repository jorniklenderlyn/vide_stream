 # StreamS3 — Video Streaming Service (FastAPI + S3 + Casdoor + Casbin)

A multi-user, production-shaped example video service:

- **Authentication** via **Casdoor** (OAuth2/OIDC authorization-code flow) with a
  branded **Vue3 + TypeScript** login page.
- **Authorization** via **Casbin** (RBAC roles + per-video `watch` permission).
- **Upload** goes browser → **S3** directly via **presigned URLs** (bytes never
  touch the app server); **playback** streams back with **HTTP Range** requests
  for chunked, seekable delivery.
- **Mock payment**: buy a video → a Casbin `watch` grant unlocks streaming.
- **SQLAlchemy Admin** back-office at `/admin` (admin-only).
- **nginx** as the single edge origin serving the SPA and proxying the API/admin.
- **Configurable storage**: same code runs on local **MinIO** or real **AWS S3**.

## Architecture

```
Browser ──▶ nginx :8080 ─┬─ /            → Vue3 SPA (built static)
                         ├─ /api, /admin → FastAPI app :8000
                         └─ (presigned PUT/GET go browser → MinIO :9000 directly)
        ──▶ Casdoor :8000  (hosted login page; redirects back to /api/auth/callback)

app (FastAPI) ─┬─ Postgres  (videos, payments, users, casbin_rule)
               ├─ Casdoor   (code→JWT exchange; cert verifies JWTs)
               └─ MinIO/S3  (video objects; presigned upload + Range streaming)
```

## Run

```bash
docker compose up --build
```

Open **http://localhost:8080** and sign in.

Five services start: `postgres`, `casdoor`, `casdoor-init` (one-shot provisioner),
`minio`, `app`, and `nginx`. The `casdoor-init` container provisions the Casdoor
organization, signing cert, application and demo users via Casdoor's REST API
(idempotent), and the `app` waits for it to finish.

| Service | URL | Notes |
|---------|-----|-------|
| App (SPA + API) | http://localhost:8080 | main entry |
| Casdoor login | http://localhost:8000 | identity provider |
| MinIO console | http://localhost:9001 | `minioadmin` / `minioadmin` |

### Demo users (password `password`)

| User | Role | Can |
|------|------|-----|
| `admin` | admin | everything, incl. `/admin`, watch any video |
| `alice` | user | upload videos, buy & watch |
| `bob` | user | upload videos, buy & watch |

Admins are configured by the `ADMIN_USERS` env var (comma-separated usernames/emails).

## How it works

1. **Login**: SPA → `/api/auth/login` → 302 to Casdoor → back to
   `/api/auth/callback?code=…`. The backend exchanges the code for a JWT, verifies
   it with the application cert, upserts the user, assigns a Casbin role, and sets
   an **httpOnly cookie** (so the plain `<video>` element can authenticate to the
   stream endpoint).
2. **Upload** (`POST /api/videos` → presigned PUT → `POST …/complete`): any
   authenticated user; the owner is granted `watch` automatically.
3. **Watch gating**: `GET /api/videos/{id}/stream` (Range) and `…/play-url`
   require `watch` on `video:{id}` — owner, admin, or purchaser only.
4. **Purchase** (`POST /api/videos/{id}/purchase`): a **mock** payment (no real
   card is processed) records a `Payment` row and grants the Casbin `watch` policy.

## Deploy with prebuilt images (no build on the server)

A GitHub Actions pipeline (`.github/workflows/docker-publish.yml`) builds the
**app** and **nginx (frontend)** images and pushes them to GHCR on every push to
`main` (and on `v*` tags). The production server then only *pulls* them —
it never builds the frontend.

Published images (lowercase owner/repo):

```
ghcr.io/<owner>/<repo>/app:latest
ghcr.io/<owner>/<repo>/nginx:latest
```

On the server (the repo still needs to be checked out for the mounted config —
`casdoor/`, `certs/`, `postgres/` — but nothing is built):

```bash
cp .env.prod.example .env         # set IMAGE_APP / IMAGE_NGINX + secrets
docker login ghcr.io              # only if the packages are private
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d
```

To update after a new CI build: `docker compose -f docker-compose.prod.yml pull && docker compose -f docker-compose.prod.yml up -d`.

> GHCR packages are **private** by default. Either make the `app`/`nginx`
> packages public in your GitHub package settings, or `docker login ghcr.io` on
> the server with a Personal Access Token that has `read:packages`.

## Point it at real AWS S3

Change the `app` env in `docker-compose.yml` (or a `.env`): set
`S3_ENDPOINT_URL=` and `S3_PUBLIC_ENDPOINT_URL=` empty, provide real
`AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` / `S3_BUCKET` / `S3_REGION`, and
`S3_FORCE_PATH_STYLE=false`. Everything else is unchanged.

## Key files

| Path | Purpose |
|------|---------|
| `app/main.py` | routes: auth, videos, streaming, purchase |
| `app/auth.py` | Casdoor OIDC flow + `get_current_user` |
| `app/authz.py` + `rbac_model.conf` | Casbin enforcer, roles, `grant_watch` |
| `app/admin.py` | sqladmin views + admin-only auth backend |
| `app/models.py` / `repository.py` / `db.py` | SQLAlchemy layer |
| `app/s3.py` | presigned URLs + Range fetch |
| `casdoor/provision.py` | idempotent Casdoor provisioning |
| `frontend/` | Vue3 + TS SPA (Vite) served by nginx |

## API

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/api/auth/login` / `/callback` / `/logout` | — | OIDC flow |
| GET | `/api/auth/me` | cookie | current user + role |
| POST | `/api/videos` | user | create + presigned PUT URL |
| POST | `/api/videos/{id}/complete` | owner | finalize upload |
| GET | `/api/videos` | user | catalog (with `owned`/`can_watch`) |
| GET | `/api/videos/{id}/stream` | watch | Range-aware chunked stream |
| GET | `/api/videos/{id}/play-url` | watch | presigned direct-from-S3 URL |
| POST | `/api/videos/{id}/purchase` | user | mock payment → grant watch |

## Notes / next steps

- Session cookie is `secure=False` for local HTTP; set `True` behind HTTPS.
- For very large files, add **S3 multipart upload**; for scale, put **CloudFront**
  in front of S3 for playback.
- The Casdoor signing cert lives in `certs/` and is shared with the app for JWT
  verification — regenerate it for any real deployment.
