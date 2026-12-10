# API Reference

Base URL: `http://localhost:8000/api` (the browser calls the Next origin, which
rewrites `/api/*` to FastAPI).

Protected endpoints use the **server-side session cookie**
`logtugas_session` (HttpOnly). There is no Bearer token in the browser.

---

## Auth

### `GET /api/auth/login?next=/reports`

Starts the MITS Account OIDC PKCE flow and returns a `302` to Zitadel. If a
valid session already exists, returns `302` to `next` without a new login.
`prompt=login` forces a fresh MITS Account login.

### `GET /api/auth/callback`

Zitadel redirect target. Verifies state/nonce/ID token, creates the local user
projection and session, sets `logtugas_session`, and redirects to `next` or the
role’s home (`/overview` for admins, `/dashboard` for wardens).

Failure codes on `/login?error=`: `access_denied`, `invalid_state`,
`token_exchange_failed`, `invalid_token`, `forbidden`, `forbidden_org`,
`idp_unavailable`, `inactive`, `db_unavailable`.

### `GET /api/auth/me`

Current user, roles, hostel, and IAM capabilities.

```json
{
  "id": "550e8400-...",
  "email": "faiz@sekolah.edu.my",
  "name": "Muhammad Faiz Bin Ahmad",
  "role": "warden",
  "is_admin": true,
  "is_warden": true,
  "roles": ["guru_biasa", "ketua_warden", "warden"],
  "hostel": "Asrama Putera",
  "status": "active",
  "can_assign": ["warden"],
  "can_revoke": ["warden"],
  "iam_ready": true
}
```

`can_assign` / `can_revoke` are `[]` for a normal warden or `admin_sekolah`.
`iam_ready: false` means the IAM call is temporarily unavailable.

### `POST /api/auth/logout`

Revokes the local session, clears the cookie, and returns the MITS Account
logout URL.

```json
{ "logoutUrl": "https://<issuer>/oidc/v1/end_session?..." }
```

The client must navigate to `logoutUrl`.

---

## Wardens (Admin only)

Management roles: `ketua_warden`, `admin_sekolah`, `super_admin`. Appointment
actions additionally require the caller to be in the IAM app’s delegator list
(`ketua_warden`, optionally `super_admin`).

### `GET /api/wardens`

List wardens with report stats. `ketua_warden` and `admin_sekolah` may read.

```json
{
  "wardens": [
    {
      "id": "...",
      "email": "faiz@sekolah.edu.my",
      "name": "Muhammad Faiz Bin Ahmad",
      "roles": ["guru_biasa", "warden"],
      "is_admin": false,
      "is_warden": true,
      "hostel": "Asrama Putera",
      "status": "active",
      "report_count": 12,
      "last_submission": "2026-07-28T..."
    }
  ]
}
```

### `GET /api/iam/users?q=aisyah&offset=0&limit=25`

Search eligible MITS IAM staff for appointment. Requires `ketua_warden`
(`canAssign` non-empty). Returns `users`, `total`, `offset`, `limit`; each user
has `id`, `displayName`, `email`, `state`, `roles`.

### `POST /api/wardens`

Appoint a real MITS IAM user as warden. The server calls IAM
`POST /users/{userId}/roles/warden` and then updates the local projection.

**Request:**

```json
{
  "user_id": "298374629834762",
  "name": "Aisyah binti Rahman",
  "email": "aisyah@mitsai.edu.my",
  "state": "USER_STATE_ACTIVE",
  "hostel": "Asrama Puteri"
}
```

- `user_id` is the IAM/Zitadel user id, not the local UUID.
- `changed: false` from IAM is a success.
- A non-active IAM user is rejected with `400`.
- A welcome email is sent best-effort.

### `PATCH /api/wardens/{id}`

Update the app-owned hostel only. Identity fields belong to MITS Account.

```json
{ "hostel": "Asrama Putera" }
```

### `PATCH /api/wardens/{id}/status`

Appoint or remove the warden role through IAM and update the local projection.

```json
{ "status": "revoked" }
```

- `revoked` calls IAM `DELETE /users/{userId}/roles/warden`; if no accepted
  role remains, local status becomes `revoked` and all sessions are revoked.
- `active` calls IAM `POST /users/{userId}/roles/warden`.
- Self-revocation is rejected with `400`.
- Requires `ketua_warden`; `admin_sekolah` receives `403`.

The old `PATCH /api/wardens/{id}/admin` endpoint is removed. Admin status is
derived from IAM roles; there is no local admin toggle.

---

## Roster

### `GET /api/roster?week_start=2026-07-27`

Get weekly roster. Defaults to current week.

```json
{
  "week_start": "2026-07-27",
  "days": [
    {
      "date": "2026-07-27",
      "day": "Isnin",
      "putera": { "id": "...", "name": "Khairul Azman" },
      "puteri": { "id": "...", "name": "Aina Maisarah" }
    }
  ]
}
```

### `GET /api/roster/today`

Get today’s duty wardens.

### `PUT /api/roster` (Admin)

Update one week’s roster. Requires exactly 7 assignments.

```json
{
  "week_start": "2026-07-27",
  "assignments": [
    { "date": "2026-07-27", "putera_warden_id": "...", "puteri_warden_id": "..." }
  ]
}
```

---

## Reports

### `GET /api/reports`

List reports with filters.

| Query Param | Type | Default | Description |
|-------------|------|---------|-------------|
| `week_start` | date | current Monday | ISO date |
| `hostel` | string | user's hostel | `Asrama Putera` / `Asrama Puteri` |
| `status` | string | — | `draft` / `submitted` / `reviewed` / `flagged` |
| `page` | int | 1 | Pagination |
| `per_page` | int | 20 | Max 50 |

### `GET /api/reports/{id}`

Full report detail with ratings, user names, and approval trail.

### `POST /api/reports` (Warden)

Create a new report. The backend resolves `duty_warden_id` from the roster and
sets `is_substitution`.

```json
{
  "date": "2026-07-29",
  "inspection_time": "07:30",
  "status": "draft",
  "ratings": {
    "rutinAktivitiMurid": { "rollCall": "4", "halaqahQuran": "3" }
  },
  "aduan_kerosakan": "TKD",
  "murid_sakit": "TLB",
  "kawalan_keselamatan": 4,
  "catatan_tambahan": ""
}
```

### `PATCH /api/reports/{id}` (Warden)

Update a draft report. Only editable by the creator while in `draft`.

### `POST /api/reports/{id}/submit` (Warden)

Submit a draft. Sets status to `submitted`.

### `POST /api/reports/{id}/review` (Admin)

Review a submitted/flagged report.

```json
{ "admin_note": "Clean report. No follow-up needed." }
```

### `POST /api/reports/{id}/flag` (Admin)

Flag a report for follow-up.

```json
{ "admin_note": "Please revise section 2." }
```

---

## Dashboard

### `GET /api/dashboard` (Warden)

Warden’s personal dashboard: stats, today’s duty, weekly progress.

### `GET /api/dashboard/admin` (Admin)

Admin overview: active wardens, pending reviews, recent entries.

---

## Health

### `GET /api/health`

```json
{ "status": "ok" }
```

---

## Error Responses

All errors return:

```json
{ "detail": "Human-readable Malay error message" }
```

IAM errors keep the Malay sentence returned by MITS IAM.

| Status | Meaning |
|--------|---------|
| 400 | Bad request (validation) |
| 401 | Session expired / missing |
| 403 | Wrong role, not a delegator, or IAM refused the write |
| 404 | Resource not found |
| 409 | Conflict (duplicate email) |
| 502 | MITS IAM / Zitadel unreachable |
