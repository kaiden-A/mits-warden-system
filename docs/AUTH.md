# Authentication

Identity belongs to **MITS Account** (Zitadel). Log Tugas never stores a
password and never signs its own access token. The API keeps a server-side
session and an HttpOnly cookie.

## Login flow

```
Browser                         Next (same origin)              FastAPI
  │                                    │                           │
  ├─ GET /api/auth/login?next=/... ───►│ rewrite ─────────────────►│
  │◄──── 302 to MITS Account ──────────┼───────────────────────────┤
  │                                    │                           │
  │  MITS Account hosted login (Zitadel)                           │
  │                                    │                           │
  ├─ GET /api/auth/callback?code=... ─►│ rewrite ─────────────────►│
  │                                    │                           │ verify state/nonce
  │                                    │                           │ exchange code (PKCE)
  │                                    │                           │ verify ID token
  │                                    │                           │ read roles
  │◄──── 302 + session cookie ─────────┼───────────────────────────┤
```

- The client is a **public PKCE client**. There is no client secret.
- The authorize scope includes the MITS org and the project audience:
  `openid profile email offline_access urn:zitadel:iam:org:project:id:<project>:aud urn:zitadel:iam:org:id:<org> urn:zitadel:iam:user:resourceowner`.
- `state` and `nonce` are random; the verifier lives only in a signed,
  HttpOnly, 10-minute `logtugas_oauth` cookie.
- The callback verifies `state` with `hmac.compare_digest`, exchanges the code
  server-side, and verifies the ID token against JWKS with `iss`,
  `aud=client_id`, `nonce`, and 60s leeway.
- A present `urn:zitadel:iam:user:resourceowner:id` must match
  `ZITADEL_ORG_ID`. A missing claim is allowed because the org scope already
  selected MITS.
- No accepted role → `/login?error=forbidden`. No local user is created.
- A database connection failure returns `/login?error=db_unavailable`; the
  engine uses `pool_pre_ping` and `pool_recycle` because Neon closes idle
  connections.

## Roles

| IAM role | Access |
|---|---|
| `warden` | Warden dashboard, reports, history |
| `ketua_warden` | Management UI + appoint/remove wardens (IAM delegator) |
| `admin_sekolah` | Management UI; cannot appoint/remove wardens unless IAM allows it |
| `super_admin` | Full management UI; platform-level override |
| dual `ketua_warden` + `warden` | Both modes; sidebar switcher |

`super_admin` is accepted at login and treated as an admin. It cannot be
granted through the delegated API, but it can be a delegator if the IAM app’s
**Hanya pemegang jawatan ini boleh mengurus** list includes it. Warden duties
still require the separate `warden` role; a `super_admin + warden` account gets
both modes.

The local `users.role` and `users.is_admin` columns are a **cached projection**
of the IAM roles. They exist so the report/roster queries keep working. IAM is
the source of truth.

- `is_admin = roles ∩ {ketua_warden, admin_sekolah}`
- `is_warden = "warden" in roles`
- `role = "admin"` when admin-only, `"warden"` when warden or dual.

## Sessions

| Item | Value |
|---|---|
| Cookie | `logtugas_session` (HttpOnly, SameSite=Lax, Secure in production) |
| Storage | `sessions` row; the DB stores only `sha256(token)` |
| TTL | 12h for admin roles, 7d for wardens (configurable) |
| Revocation | Logout, role removal, or `revoked_at` |
| IdP tokens | Access + refresh tokens, encrypted with `APP_SECRET`, used only for IAM |

`get_current_user` reads the cookie, checks expiry/revocation, and refuses a
revoked local user. There is no global auth middleware; auth is opt-in per route.

## `/api/auth/me`

Returns the user, roles, hostel, and the IAM capabilities the UI needs:

```json
{
  "id": "…",
  "email": "aisyah@mitsai.edu.my",
  "name": "Aisyah binti Rahman",
  "role": "warden",
  "is_admin": true,
  "is_warden": true,
  "roles": ["guru_biasa", "ketua_warden", "warden"],
  "hostel": "Asrama Puteri",
  "status": "active",
  "can_assign": ["warden"],
  "can_revoke": ["warden"],
  "iam_ready": true
}
```

`can_assign` / `can_revoke` come from MITS IAM `/me`. `[]` is normal for a
normal warden or an `admin_sekolah`; it is not an error. `iam_ready: false`
means the IAM call is temporarily unavailable — hide the management buttons.

## Logout

`POST /api/auth/logout` revokes the local session, clears the cookie, and
returns `{ "logoutUrl": "…" }`. The client must navigate to `logoutUrl` to end
the MITS Account session; otherwise the next login is silent.

## Security rules

- Never store passwords, JWTs, or refresh tokens in client JavaScript.
- The cookie is opaque; the DB stores only its hash.
- Revoke any previous session on callback (session fixation).
- Same-origin check on unsafe methods (`Origin`/`Referer`).
- `Cache-Control: no-store` on `/api/auth/*`.
- Never log access tokens, refresh tokens, or code verifiers.
- `APP_SECRET` must be a strong random value in production.
- Old `token` / `refreshToken` cookies are cleared on login and logout.

## Configuration

```bash
ZITADEL_ISSUER=https://<instance>.zitadel.cloud
ZITADEL_CLIENT_ID=<oidc-client-id>
ZITADEL_PROJECT_ID=<project-id>
ZITADEL_ORG_ID=<mits-org-id>
ZITADEL_REDIRECT_URI=http://localhost:3000/api/auth/callback
ZITADEL_POST_LOGOUT_URI=http://localhost:3000/login
ZITADEL_REQUIRED_ROLE=warden,ketua_warden,admin_sekolah,super_admin
ADMIN_ROLES=ketua_warden,admin_sekolah,super_admin
WARDEN_ROLE=warden

APP_SECRET=<32+ random chars>
SESSION_COOKIE_NAME=logtugas_session
WARDEN_SESSION_TTL_HOURS=168
ADMIN_SESSION_TTL_HOURS=12
COOKIE_SECURE=true
```

The exact redirect URI must be registered on the Zitadel application. In
production the client URL is the Next origin, not the FastAPI origin.
