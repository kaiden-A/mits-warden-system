# Database

## Schema

```
┌──────────┐       ┌────────────────┐       ┌──────────────┐
│  users   │       │    sessions    │       │    roster     │
├──────────┤       ├────────────────┤       ├──────────────┤
│ id (PK)  │──┐    │ token_hash (PK)│       │ id (PK)      │
│ zitadel  │  ├───>│ user_id (FK)   │       │ date (UNIQUE)│
│ roles    │  │    │ expires_at     │       │ putera_id(FK)│──┐
│ role     │  │    │ revoked_at     │       │ puteri_id(FK)│──┤
│ is_admin │  │    │ idp tokens enc │       │ updated_by   │  │
│ hostel   │  │    │ iam caps cache │       └──────────────┘  │
│ status   │  │    └────────────────┘                          │
└──────────┘  │    ┌──────────────┐    ┌──────────────┐       │
              │    │   reports    │    │report_ratings│       │
              ├───>│ id (PK)      │───>│ id (PK)      │       │
              │    │ date         │    │ report_id(FK)│       │
              ├───>│ hostel       │    │ section_id   │       │
              │    │ status       │    │ item_key     │       │
              ├───>│ submitted_by │    │ rating       │       │
              │    │ duty_warden  │    └──────────────┘       │
              ├───>│ reviewed_by  │                            │
              │    │ flagged_by   │    ┌──────────────┐       │
              │    │ inspection_tm│    │ approval_log │       │
              │    │ submitted_at │───>│ id (PK)      │       │
              │    │ reviewed_at  │    │ report_id(FK)│       │
              │    │ flagged_at   │    │ user_id (FK) │───────┘
              │    │ ...          │    │ action       │
              │    └──────────────┘    │ note         │
              │                        │ created_at   │
              └────────────────────────└──────────────┘
```

## Tables

### `users`

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID PK | Auto-generated |
| `zitadel_sub` | VARCHAR(64) UNIQUE | MITS Account subject; nullable for legacy rows |
| `email` | VARCHAR(255) UNIQUE | Projected from MITS Account |
| `name` | VARCHAR(255) | Projected from MITS Account |
| `roles` | JSONB | Cached IAM/Zitadel role keys (`["guru_biasa","warden"]`) |
| `role` | VARCHAR(20) | Cached UI projection: `admin` or `warden` |
| `is_admin` | BOOLEAN | Cached projection: `roles ∩ {ketua_warden, pentadbir, super_admin}` |
| `archived_at` | TIMESTAMPTZ | Set on read-only historical users restored from the 2026 archive |
| `email_verified` | BOOLEAN | From the ID token when present |
| `hostel` | VARCHAR(20) | `Asrama Putera` / `Asrama Puteri` / NULL for admin |
| `status` | VARCHAR(20) | `active` or `revoked` (local access cache) |
| `last_login_at` | TIMESTAMPTZ | |
| `created_at` | TIMESTAMPTZ | |
| `updated_at` | TIMESTAMPTZ | |

`password_hash` and `must_change_password` are legacy columns. They are kept
nullable/ignored for one release so a rollback is possible, then dropped by the
cleanup migration. The new flow never reads or writes them.

### `sessions`

| Column | Type | Notes |
|--------|------|-------|
| `token_hash` | VARCHAR(64) PK | sha256 of the cookie token |
| `user_id` | UUID FK→users | Cascade delete |
| `created_at` | TIMESTAMPTZ | |
| `expires_at` | TIMESTAMPTZ | 12h admin / 7d warden |
| `revoked_at` | TIMESTAMPTZ | Logout or role removal |
| `last_used_at` | TIMESTAMPTZ | Throttled to 5 minutes |
| `user_agent` / `ip` | VARCHAR | Audit hints |
| `idp_access_token_enc` | TEXT | Fernet-encrypted Zitadel access token |
| `idp_refresh_token_enc` | TEXT | Fernet-encrypted refresh token |
| `idp_access_expires_at` | TIMESTAMPTZ | Refresh threshold |
| `idp_scope` | VARCHAR(500) | Token response scope |
| `iam_capabilities` | JSONB | Cached IAM `/me` response |
| `iam_checked_at` | TIMESTAMPTZ | 60-second capability cache |

The plaintext cookie token is never stored. IdP tokens are encrypted with a
key derived from `APP_SECRET` and are cleared on logout/revocation.

### `roster`

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID PK | |
| `date` | DATE UNIQUE | Calendar date |
| `putera_warden_id` | UUID FK→users | Warden on duty for Asrama Putera |
| `puteri_warden_id` | UUID FK→users | Warden on duty for Asrama Puteri |
| `updated_by` | UUID FK→users | Admin who last updated |
| `updated_at` | TIMESTAMPTZ | |

### `reports`

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID PK | |
| `date` | DATE | Report date |
| `hostel` | VARCHAR(20) | `Asrama Putera` or `Asrama Puteri` |
| `submitted_by` | UUID FK→users | Who filled the report |
| `duty_warden_id` | UUID FK→users | Who was rostered |
| `is_substitution` | BOOLEAN | true if submitter ≠ duty warden |
| `inspection_time` | TIME | |
| `status` | VARCHAR(20) | `draft` → `submitted` → `reviewed` / `flagged` |
| `submitted_at` | TIMESTAMPTZ | |
| `reviewed_by` | UUID FK→users | |
| `reviewed_at` | TIMESTAMPTZ | |
| `flagged_by` | UUID FK→users | |
| `flagged_at` | TIMESTAMPTZ | |
| `admin_note` | TEXT | |
| `aduan_kerosakan` | TEXT | Damage report (default `TKD`) |
| `murid_sakit` | TEXT | Sick students (default `TLB`) |
| `kawalan_keselamatan` | SMALLINT | Security rating 1–5 |
| `catatan_tambahan` | TEXT | Additional notes |
| `created_at` | TIMESTAMPTZ | |
| `updated_at` | TIMESTAMPTZ | |

**Constraint:** UNIQUE(date, hostel) — one report per date per hostel.

### `report_ratings`

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID PK | |
| `report_id` | UUID FK→reports | Cascade delete |
| `section_id` | VARCHAR(50) | e.g. `rutinAktivitiMurid` |
| `item_key` | VARCHAR(50) | e.g. `rollCall` |
| `rating` | VARCHAR(2) | `1`–`4`, `NA`, or empty |

**Constraint:** UNIQUE(report_id, section_id, item_key)

### `approval_log`

Immutable audit trail.

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID PK | |
| `report_id` | UUID FK→reports | Cascade delete |
| `user_id` | UUID FK→users | Who performed the action |
| `action` | VARCHAR(20) | `created`, `submitted`, `reviewed`, `flagged` |
| `note` | TEXT | Optional admin note |
| `created_at` | TIMESTAMPTZ | |

### `refresh_tokens` (legacy)

The pre-IAM refresh-token table. It is no longer read or written and is
dropped by the cleanup migration after the new flow has been verified.

## Migrations

```bash
# Create new migration
alembic revision --autogenerate -m "description"

# Apply migrations
alembic upgrade head

# Rollback one step
alembic downgrade -1
```

## Sections Reference

52 rating items across 7 sections:

| Section | Items |
|---------|-------|
| `rutinAktivitiMurid` | halaqahQuran, rollCall, riadhah, muraqabah, prep, tabassam, melawat, gotongRoyong, tidur |
| `tarbiyyahRohaniyyah` | qiamullail, kuliahSubuh, subuh, zohor, asar, azkarMaghrib, kuliahMaghrib, isya, usrahMurid, bacaanAlMulk |
| `kebersihanArasBawah` | lobi, musolla, storSukan, storKebersihan, bilikDobi, bilikIsolasi, bilikICT, tandas, ampaiBaju |
| `kebersihanAras1` | bilikDorm, koridor, bilikPantri, tandas, bilikPrep, bilikIron, bilikRekreasi |
| `kebersihanAras2` | (same as Aras 1) |
| `kebersihanAras3` | (same as Aras 1) |
| `dewanMakan` | sarapan, minumPagi, makanTengahari, minumPetang, makanMalam, minumMalam |
