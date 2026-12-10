# MITS IAM integration

Log Tugas uses **MITS IAM** as the only writer of Zitadel roles. The warden app
never holds a Zitadel management token and never sends a full role list.

Contract: `C:/Users/Kaiden-A/projects/mits-iam/integration.md`.

## The one rule

> Only MITS IAM writes roles to Zitadel.

The warden app calls IAM's `/api/delegated` with the **signed-in user's**
Zitadel access token. IAM identifies the app from the token's `azp` claim and
performs one additive role operation at a time.

## Prerequisites

1. The app is registered under **Aplikasi** in MITS IAM with:
   - Callback: `http://localhost:3000/api/auth/callback` and the production callback.
   - Post-logout: `http://localhost:3000/login` and the production login URL.
   - Jawatan yang diterima: `warden`, `ketua_warden`, `admin_sekolah`, `super_admin`.
   - Jawatan yang boleh diberikan: `warden`.
   - Hanya pemegang jawatan ini boleh mengurus: `ketua_warden`
     (add `super_admin` here if super admins should also appoint wardens).
2. The OIDC client is a **public PKCE client with JWT access tokens**. IAM
   reads `azp` from the access token, so an opaque token will not work.
3. `warden` and `ketua_warden` exist **and are in the MITS project grant**.
   Creating a role is not enough. The IAM bot cannot write the project grant
   (403); an ORG_OWNER in the owner org must add the roles.
   `super_admin` is a platform role and is never assignable through the
   delegated API; it may appear in the delegator list.
4. Every warden is a real MITS Account user. The app cannot create users.
5. A warden target must hold `guru_biasa` (or another role in IAM's
   `TEACHER_ROLES` eligibility list). IAM rejects a non-staff target.

> **Role spelling:** the IAM configuration currently says `guru_displin`. The
> real role is `guru_disiplin`. If `TEACHER_ROLES` is `guru_biasa,guru_displin`,
> a teacher who only holds `guru_disiplin` will not appear as an eligible
> target. Set `TEACHER_ROLES=guru_biasa,guru_disiplin` (or just `guru_biasa`).

## Configuration

```bash
MITS_IAM_BASE_URL=https://mits-iam.elysiaa.com
# or the full delegated base:
# IAM_API_URL=https://mits-iam.elysiaa.com/api/delegated
```

The app normalizes `MITS_IAM_BASE_URL` to
`https://<console>/api/delegated`. It calls IAM from the server, never from the
browser.

## API used

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/me` | Caller roles + `canAssign` / `canRevoke` |
| `GET` | `/users?q=&offset=&limit=` | Eligible staff search |
| `POST` | `/users/{userId}/roles/{roleKey}` | Assign one role |
| `DELETE` | `/users/{userId}/roles/{roleKey}` | Revoke one role |

All calls send `Authorization: Bearer <user access token>`. There is no API
key and no `X-App-Id` header.

## Add warden flow

```
Ketua Warden                Log Tugas server                 MITS IAM
    │                              │                            │
    ├─ search staff ──────────────►│ GET /users?q=… ───────────►│
    │◄──── eligible staff ─────────┤◄───────────────────────────┤
    │                              │                            │
    ├─ POST /api/wardens ─────────►│ 1. GET /me (canAssign) ───►│
    │  { user_id, hostel }         │ 2. POST /users/…/roles/… ─►│
    │                              │ 3. local projection         │
    │                              │ 4. Brevo welcome email      │
    │◄──── warden row ─────────────┤                            │
```

- The role key is read from `canAssign`; `"warden"` is not hardcoded in the
  appointment code.
- `changed: false` is a success. Do not show an error.
- The local user row is a projection of the IAM user. It is created/updated by
  the appointment and by login.
- An inactive IAM user (`state` not `USER_STATE_ACTIVE`) is rejected.
- If the email fails, the appointment still succeeds; the failure is logged.

## Remove / reinstate flow

```
PATCH /api/wardens/{id}/status
  { "status": "revoked" }  → IAM DELETE /users/{id}/roles/warden
  { "status": "active"  }  → IAM POST   /users/{id}/roles/warden
```

- A target without `zitadel_sub` is resolved by an exact email search in IAM.
- Revoking removes only the `warden` role. If the person still holds
  `ketua_warden` or `admin_sekolah`, their admin access stays.
- When no accepted role remains, the local status becomes `revoked` and all
  their sessions are revoked.
- The app blocks revoking your own warden role.
- Reinstating a role sends the welcome email only when IAM reports a change.

## Error mapping

The IAM error sentence is shown to the user as-is.

| IAM status | App behaviour |
|---|---|
| `401` | Session/identity invalid. Ask the user to sign in again. |
| `403` | Show the IAM sentence. Do not retry. |
| `404` | Refresh the list. |
| `422` | Bad input. Show the sentence. |
| `502` | IAM/ Zitadel unreachable. Retry later. |

Common `403` messages:

| Message | Cause |
|---|---|
| `Aplikasi ini tidak dibenarkan mengurus jawatan.` | Delegation lists are empty |
| `Anda tidak mempunyai jawatan untuk mengurus jawatan pengguna.` | Caller is not `ketua_warden` |
| `Aplikasi ini tidak dibenarkan mengurus jawatan itu.` | Role is not in `Jawatan yang boleh diberikan` |
| `Jawatan pentadbir tidak boleh diurus melalui aplikasi.` | Attempted an admin role |
| `Pengguna itu bukan kakitangan yang layak.` | Target has no teaching role |

## Testing checklist

- [ ] A ketua warden sees “Tambah Warden”; a warden and `admin_sekolah` do not.
- [ ] Search returns eligible staff only.
- [ ] Add warden creates the Zitadel role, the local row, and the welcome email.
- [ ] Add the same warden twice returns success with `changed: false`.
- [ ] The action appears in IAM **Aktiviti** with `via: delegated`.
- [ ] Remove warden removes the role, revokes local sessions, and the target
      loses access on next login.
- [ ] A dual ketua+warden who is removed as warden keeps admin access.
- [ ] A revoked ketua loses the buttons within ~60 seconds; a forced write
      returns `403`.
- [ ] An expired/invalid access token returns `401` and the admin signs in again.
- [ ] `admin_sekolah` never sees the appointment buttons.
