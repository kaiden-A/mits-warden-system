# Architecture

## System Overview

```
┌─────────────┐         ┌──────────────┐         ┌────────────┐
│  Next.js    │ ──────> │  FastAPI     │ ──────> │ PostgreSQL │
│  Frontend   │ <────── │  Backend     │ <────── │  (Neon)    │
│  :3000      │ rewrite │  :8000       │   SQL   │            │
└─────────────┘         └──────┬───────┘         └────────────┘
                               │
              ┌────────────────┼─────────────────┐
              │                │                 │
        MITS Account      MITS IAM           Brevo
        (Zitadel OIDC)    (delegated API)    (email)
```

## Project Structure

```
├── server/
│   ├── app/
│   │   ├── main.py                 # FastAPI app entry, CORS, lifespan
│   │   ├── config.py               # Pydantic Settings (.env)
│   │   ├── database.py             # SQLAlchemy engine + session
│   │   ├── dependencies.py         # Auth deps (get_current_user, require_admin)
│   │   │
│   │   ├── models/                 # SQLAlchemy ORM models
│   │   │   ├── user.py             # User (IAM projection + cached roles)
│   │   │   ├── session.py          # Server-side sessions + encrypted IdP tokens
│   │   │   ├── report.py           # Report, ReportRating, ApprovalLog
│   │   │   └── roster.py           # Daily roster
│   │   │
│   │   ├── schemas/                # Pydantic request/response schemas
│   │   │   ├── auth.py             # MeOut, LogoutResponse
│   │   │   ├── iam.py              # Delegated user / capability shapes
│   │   │   ├── user.py
│   │   │   ├── report.py
│   │   │   ├── roster.py
│   │   │   └── dashboard.py
│   │   │
│   │   ├── routers/                # API route handlers
│   │   │   ├── auth.py             # /api/auth/login|callback|me|logout
│   │   │   ├── wardens.py          # /api/wardens/* (calls IAM)
│   │   │   ├── iam.py              # /api/iam/users (delegated search)
│   │   │   ├── roster.py           # /api/roster/*
│   │   │   ├── reports.py          # /api/reports/*
│   │   │   └── dashboard.py        # /api/dashboard/*
│   │   │
│   │   ├── services/               # Business logic
│   │   │   ├── auth_service.py     # sessions, JIT projection, capabilities
│   │   │   ├── security.py         # PKCE, signed OAuth cookie, encryption
│   │   │   ├── zitadel.py          # async OIDC client
│   │   │   ├── iam.py              # async MITS IAM delegated client
│   │   │   ├── report_service.py
│   │   │   ├── roster_service.py
│   │   │   ├── dashboard_service.py
│   │   │   └── email_service.py    # Brevo
│   │   │
│   │   ├── email_templates/        # HTML + text email templates
│   │   │   ├── warden_welcome.html
│   │   │   └── warden_welcome.txt
│   │   │
│   │   └── utils/
│   │       └── timezone.py         # Malaysia time helpers
│   │
│   ├── alembic/                    # Database migrations
│   ├── scripts/
│   │   └── seed.py                 # Seed data script
│   ├── pyproject.toml
│   └── .env.example
│
├── client/                         # Next.js frontend
│   ├── app/
│   │   ├── (admin)/                # Admin routes
│   │   ├── (auth)/                 # Auth routes
│   │   ├── (warden)/               # Warden routes
│   │   ├── components/             # Shared UI components
│   │   ├── hooks/                  # Custom React hooks
│   │   └── lib/                    # Utilities
│   ├── next.config.ts
│   └── package.json
│
├── docs/
└── README.md
```

## Data Flow

### Report Submission (Substitution)
```
Warden B logs in
  → GET /roster/today → sees Warden A is duty warden
  → Creates report with is_substitution=true
  → POST /reports → Backend links duty_warden_id=Warden A
  → Email sent to Warden A: "Warden B submitted report on your behalf"
```

### Auth Flow
```
Client                          Server                         Zitadel
  │                                │                              │
  │  GET /api/auth/login           │                              │
  │  <── 302 to MITS Account ──────┼─────────────────────────────►│
  │                                │                              │
  │  GET /api/auth/callback?code=  │                              │
  │                                │  verify PKCE/state/nonce ───►│
  │                                │  verify ID token (JWKS) ────►│
  │  <── 302 + logtugas_session ───┤                              │
  │                                │                              │
  │  GET /api/reports              │                              │
  │  Cookie: logtugas_session      │  session row + local user    │
  │  <── 200 OK                    │                              │
```

### Warden Appointment Flow
```
Ketua Warden → POST /api/wardens → FastAPI → MITS IAM (one role write)
                                         → local user projection
                                         → Brevo welcome email
```

## Route -> Service -> Model Mapping

| Router | Service | Model / dependency |
|--------|---------|-------------------|
| `auth.py` | `auth_service.py`, `security.py`, `zitadel.py` | `User`, `Session` |
| `wardens.py` | `iam.py`, `auth_service.py`, `email_service.py` | `User` |
| `iam.py` | `iam.py` | — |
| `roster.py` | `roster_service.py` | `Roster` |
| `reports.py` | `report_service.py` | `Report`, `ReportRating`, `ApprovalLog` |
| `dashboard.py` | `dashboard_service.py` | `User`, `Report`, `Roster` |
