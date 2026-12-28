# Deployment

## Shape

| Piece | Host | Notes |
|---|---|---|
| Client | Vercel (Next 16) | Owns the public origin; rewrites `/api/*` |
| API | Cloud Run (FastAPI) | Session cookie set through the rewrite |
| Database | Neon Postgres | Run Alembic manually |
| Identity | MITS Account / Zitadel | Public PKCE client |
| Roles | MITS IAM | Only IAM writes Zitadel roles |
| Email | Brevo | Verified sender |

The browser only sees the client origin. FastAPI sets `logtugas_session` on
that origin through the Next rewrite.

## Server (FastAPI)

```bash
cd server
uv sync --no-dev
uv run alembic upgrade head
uv run python -m uvicorn app.main:app --host 0.0.0.0 --port 8080
```

### Environment

```bash
DATABASE_URL=postgresql://...neon.tech/neondb?sslmode=require
ENVIRONMENT=production

APP_SECRET=<32+ random chars>
APP_URL=https://<client-domain>
WEB_ORIGIN=https://<client-domain>
SESSION_COOKIE_NAME=logtugas_session
WARDEN_SESSION_TTL_HOURS=168
ADMIN_SESSION_TTL_HOURS=12
COOKIE_SECURE=true

ZITADEL_ISSUER=https://<instance>.zitadel.cloud
ZITADEL_CLIENT_ID=<oidc-client-id>
ZITADEL_PROJECT_ID=<project-id>
ZITADEL_ORG_ID=<mits-org-id>
ZITADEL_REDIRECT_URI=https://<client-domain>/api/auth/callback
ZITADEL_POST_LOGOUT_URI=https://<client-domain>/login
ZITADEL_REQUIRED_ROLE=warden,ketua_warden,pentadbir,super_admin
ADMIN_ROLES=ketua_warden,pentadbir,super_admin
WARDEN_ROLE=warden

MITS_IAM_BASE_URL=https://mits-iam.elysiaa.com
BREVO_API_KEY=<brevo-key>
EMAIL_FROM=info@elysiaa.com
EMAIL_FROM_NAME=Mits Warden
EMAIL_ENABLED=true
# FRONTEND_URL defaults to APP_URL
```

`ENVIRONMENT` must be `production` or `prod`. The app refuses to start if
`APP_SECRET`, `ZITADEL_CLIENT_ID`, `ZITADEL_ISSUER`, `ZITADEL_ORG_ID`,
`ZITADEL_PROJECT_ID`, the IAM URL, or `COOKIE_SECURE=true` are missing.

### Migrations

1. **Migration 1** (`7c8d9e0f1a2b`): adds `sessions`, `users.zitadel_sub`,
   `users.roles`, `users.email_verified`; makes `password_hash` nullable.
   Keep `refresh_tokens` and password columns for rollback.
2. Verify login, add, remove, and email in the deployed app.
3. **Migration 2** (cleanup, after soak): drop `password_hash`,
   `must_change_password`, and `refresh_tokens`.

Back up the database before each step.

## Client (Next.js / Vercel)

```bash
cd client
npm ci
npm run build
```

### Environment

```bash
API_ORIGIN=https://<cloud-run-url>
BACKEND_URL=https://<cloud-run-url>
NEXT_PUBLIC_SESSION_COOKIE=logtugas_session
```

- `API_ORIGIN` is used by the `/api/:path*` rewrite.
- `BACKEND_URL` is used by the existing route-handler proxies (reports, roster,
  students, dashboard).
- Both point at the same FastAPI service.

The Vercel region should stay `sin1` (see `client/vercel.json`).

## Zitadel / MITS IAM setup

1. In **MITS IAM → Aplikasi**, register `Sistem Laporan Warden` with:
   - callbacks: local + production `/api/auth/callback`
   - post-logout: local + production `/login`
   - accepted roles: `warden`, `ketua_warden`, `pentadbir`
2. In the app’s **Jawatan** tab:
   - **Jawatan yang boleh diberikan**: `warden`
   - **Hanya pemegang jawatan ini boleh mengurus**: `ketua_warden`
3. Copy the client ID into `ZITADEL_CLIENT_ID`.
4. Ensure `warden`, `ketua_warden`, and `pentadbir` are in the MITS project
   grant. The IAM bot cannot write the grant; an owner-org ORG_OWNER must add
   them. `super_admin` is a platform-level role and is not grantable via IAM.
5. Ensure the OIDC app issues **JWT access tokens** and asserts project roles.

## Brevo

- Verify the sender address or domain (`info@elysiaa.com`).
- Set `BREVO_API_KEY`.
- Send a test appointment and check Brevo’s transactional log.

## Health check

```bash
GET /api/health
→ { "status": "ok" }
```

## Rollback

- Before cleanup: redeploy the previous server/client. Migration 1 is additive
  and the old password columns still exist.
- After cleanup: restore the database backup and redeploy the previous build.
