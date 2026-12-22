# Log Tugas — Warden Duty Report Management System

Sistem pengurusan laporan tugasan warden untuk MITS Klang. Backend FastAPI + frontend Next.js.

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python 3.13+, FastAPI, SQLAlchemy 2.0 (async) |
| Database | PostgreSQL (Neon serverless) |
| Migrations | Alembic |
| Auth | MITS Account via Zitadel OIDC PKCE + server-side sessions |
| Authorization | MITS IAM roles (`warden`, `ketua_warden`, `admin_sekolah`) |
| Email | Brevo transactional email |
| Frontend | Next.js 16, TypeScript, Tailwind CSS |

## Quick Start

```bash
# Server
cd server
uv sync
cp .env.example .env   # fill in secrets
alembic upgrade head
uv run python -m uvicorn app.main:app --reload

# Client (separate terminal)
cd client
npm install
npm run dev
```

The browser talks to the Next origin. Next rewrites `/api/*` to FastAPI, so the
session cookie stays on one origin.

## Documentation

All documentation is in [docs/](./docs/):

| Document | Description |
|----------|-------------|
| [ARCHITECTURE.md](./docs/ARCHITECTURE.md) | System architecture & data flow |
| [SETUP.md](./docs/SETUP.md) | Local development setup |
| [API.md](./docs/API.md) | Full API reference |
| [DATABASE.md](./docs/DATABASE.md) | Schema, tables, migrations |
| [AUTH.md](./docs/AUTH.md) | MITS Account login, sessions, roles |
| [IAM-INTEGRATION.md](./docs/IAM-INTEGRATION.md) | Add/remove warden through MITS IAM |
| [EMAIL.md](./docs/EMAIL.md) | Brevo email service |
| [DEPLOYMENT.md](./docs/DEPLOYMENT.md) | Production deployment |

## Environment Variables

See [server/.env.example](./server/.env.example) and
[client/.env.example](./client/.env.example). Never commit `.env` files.
