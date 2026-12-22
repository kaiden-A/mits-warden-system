# Email Service

Outbound email uses **Brevo** over HTTPS. The sender must be verified in the
Brevo account. Messages are Jinja2 templates with an HTML part and a plain-text
part in `server/app/email_templates/`.

## Configuration

```bash
BREVO_API_KEY=xkeysib-...
EMAIL_FROM=info@elysiaa.com
EMAIL_FROM_NAME=Mits Warden
EMAIL_ENABLED=true
DEV_EMAIL_RECIPIENTS=
# FRONTEND_URL is optional; it defaults to APP_URL
```

- `EMAIL_ENABLED=false` (or a missing key) logs the rendered text instead of
  sending.
- `DEV_EMAIL_RECIPIENTS` redirects every dev email to one address and adds a
  visible DEV banner.

## Current trigger

### Warden appointed

**When:** `POST /api/wardens` creates a warden, or `PATCH
/api/wardens/{id}/status` reinstates one with `changed: true`.

**To:** The warden's MITS Account email.

**Content:**

- Congratulations and hostel assignment.
- “Log masuk menggunakan akaun MITS anda.”
- A “Log Masuk dengan MITS Account” button.
- No password and no temporary credential.

**Template:** `server/app/email_templates/warden_welcome.html` + `.txt`.

Email is best-effort: a failed send is logged and does not fail the
appointment. A future substitution notice can reuse `send_email()` and a new
template pair.

## Architecture

```
app/services/email_service.py
├── send_email()              # Brevo HTTPS POST, HTML + text
├── render_email()            # Jinja2 render of <name>.html/.txt
├── parse_from()              # "Name <email>" support
└── notify_warden_created()   # Appointment wrapper
```

## Adding a new email

1. Add `<name>.html` and `<name>.txt` in `server/app/email_templates/`.
2. Add a wrapper in `email_service.py` using `render_email()` and `send_email()`.
3. Call it after the business transaction; log failure, do not fail the request.

## Sender

`EMAIL_FROM` / `EMAIL_FROM_NAME`. The address or domain must be verified in
Brevo. All messages currently use `info@elysiaa.com` in development.
