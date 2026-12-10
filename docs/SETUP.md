# Setup Guide

## Prerequisites

- Python 3.13+
- Node.js 20+
- PostgreSQL (local or [Neon](https://neon.tech) serverless)
- A Zitadel OIDC app registered in MITS IAM
- A Brevo API key and verified sender

## Server

```bash
cd server
uv sync
cp .env.example .env
# Fill in DATABASE_URL, APP_SECRET, ZITADEL_*, MITS_IAM_BASE_URL, BREVO_API_KEY
alembic upgrade head
uv run python -m uvicorn app.main:app --reload --port 8000
```

API: `http://localhost:8000/api/health`, Swagger: `http://localhost:8000/docs`.

## Client

```bash
cd client
npm install
npm run dev
```

Client: `http://localhost:3000`. It rewrites `/api/*` to FastAPI.

## Environment Variables

### Server

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `DATABASE_URL` | Yes | — | PostgreSQL connection string |
| `ENVIRONMENT` | No | `development` | `production`/`prod` enables fail-fast checks |
| `APP_SECRET` | Yes (prod) | dev secret | Signs OAuth cookie; encrypts IdP tokens |
| `APP_URL` | Yes | `http://localhost:3000` | Public client origin |
| `WEB_ORIGIN` | Yes | `http://localhost:3000` | Origin check for unsafe methods |
| `SESSION_COOKIE_NAME` | No | `logtugas_session` | HttpOnly session cookie |
| `WARDEN_SESSION_TTL_HOURS` | No | `168` | Warden session TTL |
| `ADMIN_SESSION_TTL_HOURS` | No | `12` | Admin session TTL |
| `COOKIE_SECURE` | Prod | `false` | Must be `true` over HTTPS |
| `ZITADEL_ISSUER` | Yes | — | MITS Account issuer |
| `ZITADEL_CLIENT_ID` | Yes | — | Public PKCE client id |
| `ZITADEL_PROJECT_ID` | Yes | — | Project whose roles are asserted |
| `ZITADEL_ORG_ID` | Yes | — | MITS organization id |
| `ZITADEL_REDIRECT_URI` | Yes | localhost callback | Exact registered callback |
| `ZITADEL_POST_LOGOUT_URI` | Yes | localhost login | Registered post-logout URI |
| `ZITADEL_REQUIRED_ROLE` | No | `warden,ketua_warden,admin_sekolah,super_admin` | Roles that may enter |
| `ADMIN_ROLES` | No | `ketua_warden,admin_sekolah,super_admin` | Roles that unlock management |
| `WARDEN_ROLE` | No | `warden` | Warden role key |
| `MITS_IAM_BASE_URL` | Yes | `https://mits-iam.elysiaa.com` | IAM console host |
| `BREVO_API_KEY` | Yes | — | Brevo transactional API key |
| `EMAIL_FROM` / `EMAIL_FROM_NAME` | No | `info@elysiaa.com` / `Mits Warden` | Verified sender |
| `EMAIL_ENABLED` | No | `true` | Set false to log only |
| `DEV_EMAIL_RECIPIENTS` | No | — | Redirect dev email |
| `FRONTEND_URL` | No | `APP_URL` | Optional email-link override |

### Client

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `API_ORIGIN` | Yes | `http://localhost:8000` | FastAPI origin for the `/api` rewrite |
| `BACKEND_URL` | Yes | `API_ORIGIN` | Existing route-handler proxies |
| `NEXT_PUBLIC_SESSION_COOKIE` | No | `logtugas_session` | Must match the API |
| `STUDENT_API_URL` | Existing | — | Student data API used by the warden report form (unchanged) |

## Seed Data

The old password-based seed is gone. `server/scripts/seed.py` now creates
**demo rows only** for UI development; they have no `zitadel_sub` and cannot
sign in through MITS Account. A later real login with the same email adopts the
row.

Real users are created by logging in with MITS Account or by a Ketua Warden
appointing them from the wardens page. Never create production users locally.

## Checks

```bash
cd server
uv run ruff check .
uv run pyright app
uv run pytest

# Optional live dev-database tests (create and delete temporary users):
# PowerShell: $env:RUN_DB_TESTS="1"; uv run pytest
# Bash:       RUN_DB_TESTS=1 uv run pytest

cd client
npx tsc --noEmit
npm run build
```
