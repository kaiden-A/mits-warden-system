"""Transactional email through Brevo.

The sender must be a verified sender or domain in the Brevo account. Messages
are Jinja templates in ``server/app/email_templates``; each message has an HTML
part and a plain-text part. A failed send is logged and returns False; it never
fails the warden appointment.
"""

from __future__ import annotations

import logging
from html import escape
from pathlib import Path
from typing import Any

import httpx
from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.config import settings

BREVO_URL = "https://api.brevo.com/v3/smtp/email"
TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "email_templates"

_env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
    trim_blocks=True,
    lstrip_blocks=True,
)

logger = logging.getLogger(__name__)


class EmailError(RuntimeError):
    pass


def parse_from(raw: str) -> tuple[str, str]:
    """EMAIL_FROM is either 'Name <email@x>' or 'email@x'."""
    raw = (raw or "").strip()
    if "<" in raw and raw.endswith(">"):
        name, _, address = raw.partition("<")
        return name.strip().strip('"'), address[:-1].strip()
    return settings.EMAIL_FROM_NAME.strip(), raw


def render_email(name: str, context: dict[str, Any]) -> dict[str, str]:
    return {
        "html": _env.get_template(f"{name}.html").render(**context),
        "text": _env.get_template(f"{name}.txt").render(**context),
    }


def _resolve_recipient(to_email: str) -> tuple[str, bool]:
    if settings.dev_email_recipient_list:
        return settings.dev_email_recipient_list[0], True
    return to_email, False


def _with_dev_banner(html: str, original_to: str, actual_to: str) -> str:
    banner = (
        '<div style="margin:0 0 16px;padding:10px 14px;border:1px solid #f0c36d;'
        'border-radius:10px;background:#fff7e0;color:#7a4a00;font-family:Arial,'
        'sans-serif;font-size:12px;line-height:1.5;">'
        "<strong>E-MEL DEV</strong> — asalnya kepada "
        f"<strong>{escape(original_to)}</strong>; dihantar kepada "
        f"<strong>{escape(actual_to)}</strong>."
        "</div>"
    )
    body_start = html.lower().find("<body")
    if body_start == -1:
        return banner + html
    body_end = html.find(">", body_start)
    if body_end == -1:
        return banner + html
    return html[: body_end + 1] + banner + html[body_end + 1 :]


async def send_email(
    to_email: str,
    subject: str,
    html_content: str,
    text_content: str | None = None,
    *,
    to_name: str | None = None,
    tags: list[str] | None = None,
) -> bool:
    actual_to, redirected = _resolve_recipient(to_email)
    subject_out = f"[DEV → {to_email}] {subject}" if redirected else subject
    html_out = (
        _with_dev_banner(html_content, to_email, actual_to)
        if redirected
        else html_content
    )

    if not settings.EMAIL_ENABLED or not settings.BREVO_API_KEY:
        logger.info(
            "[email mock] to=%s original=%s subject=%r\n%s",
            actual_to,
            to_email,
            subject_out,
            text_content or "",
        )
        return True

    sender_name, sender_email = parse_from(settings.EMAIL_FROM)
    sender: dict[str, str] = {"email": sender_email}
    if sender_name:
        sender["name"] = sender_name

    recipient: dict[str, str] = {"email": actual_to}
    if to_name:
        recipient["name"] = to_name

    payload: dict[str, Any] = {
        "sender": sender,
        "to": [recipient],
        "subject": subject_out,
        "htmlContent": html_out,
    }
    if text_content:
        payload["textContent"] = text_content
    if tags:
        payload["tags"] = tags

    headers = {
        "api-key": settings.BREVO_API_KEY,
        "accept": "application/json",
        "content-type": "application/json",
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(BREVO_URL, headers=headers, json=payload)
    except httpx.HTTPError as exc:
        logger.warning("[email] Brevo request failed for %s: %s", actual_to, exc)
        return False

    if response.status_code >= 400:
        logger.warning(
            "[email] Brevo rejected %s (%s): %s",
            actual_to,
            response.status_code,
            response.text[:300],
        )
        return False

    logger.info(
        "[email] sent to %s (original=%s, redirected=%s, subject=%r)",
        actual_to,
        to_email,
        redirected,
        subject_out,
    )
    return True


async def notify_warden_created(
    to_email: str,
    name: str,
    hostel: str,
) -> bool:
    try:
        context = {
            "name": name,
            "hostel": hostel,
            "email": to_email,
            "login_url": settings.email_base_url + "/login",
            "app_name": "Log Tugas",
        }
        parts = render_email("warden_welcome", context)
        return await send_email(
            to_email,
            "Anda dilantik sebagai Warden — Log Tugas",
            parts["html"],
            parts["text"],
            to_name=name,
            tags=["warden-welcome"],
        )
    except Exception:
        logger.exception("[email] could not render or send warden welcome to %s", to_email)
        return False
