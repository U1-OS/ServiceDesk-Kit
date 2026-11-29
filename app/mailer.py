"""Outbound email queue with an optional SMTP transport, plus an SMS hook.

Messages are always written to the queue first. When SMTP is not configured,
email stays queued and nothing is sent. SMS stays queued until the process
attaches ``app.state.sms_transport``, a callable ``(phone, body) -> None``.
"""
from __future__ import annotations

import smtplib
from email.message import EmailMessage

from . import email_templates
from .i18n import t
from .security import now_iso


class Mailer:
    def __init__(self, settings, transport=None):
        self.settings = settings
        self.transport = transport

    def configured(self) -> bool:
        return bool(self.settings.smtp_host and self.settings.smtp_from)

    def deliver(self, message: dict) -> None:
        payload = {
            "from": self.settings.smtp_from,
            "to": message["to_address"],
            "subject": message["subject"],
            "body": message["body"],
            "html": self.html_for(message),
        }
        if self.transport is not None:
            self.transport(payload)
            return
        _smtp_send(self.settings, payload)


    def html_for(self, message: dict) -> str:
        colours = getattr(self.settings, "colours", None) or {}
        return email_templates.render(
            message.get("kind") or "", message["subject"], message["body"],
            business=getattr(self.settings, "business_name", "") or "", accent=colours.get("blue", "#6d4aff"),
            logo=getattr(self.settings, "logo", "") or "",
        )


def enqueue(conn, *, channel: str, kind: str, to_address: str, subject: str, body: str, booking_id: int | None, scheduled_for: str) -> int:
    if channel not in {"email", "sms"}:
        raise ValueError("channel")
    return conn.execute(
        """INSERT INTO outbound_messages(channel,kind,to_address,subject,body,status,booking_id,scheduled_for,created_at,detail)
           VALUES(?,?,?,?,?,'queued',?,?,?,'')""",
        (channel, kind, to_address, subject, body, booking_id, scheduled_for, now_iso()),
    ).lastrowid


def skip_queued(conn, booking_id: int, detail: str) -> None:
    conn.execute(
        "UPDATE outbound_messages SET status='skipped', detail=? WHERE booking_id=? AND status='queued'",
        (detail[:500], booking_id),
    )


def process_due(conn, mailer: Mailer, sms_transport, now: str | None = None) -> dict:
    moment = now or now_iso()
    rows = conn.execute(
        """SELECT * FROM outbound_messages
           WHERE status='queued' AND scheduled_for<=?
           ORDER BY id""",
        (moment,),
    ).fetchall()
    sent = failed = email_held = sms_held = 0
    for row in rows:
        if row["channel"] == "email":
            if not mailer.configured():
                email_held += 1
                continue
            try:
                mailer.deliver(row)
            except Exception as exc:
                failed += 1
                conn.execute(
                    "UPDATE outbound_messages SET status='failed', detail=? WHERE id=?",
                    (str(exc)[:200], row["id"]),
                )
                continue
            sent += 1
            conn.execute(
                "UPDATE outbound_messages SET status='sent', sent_at=?, detail='' WHERE id=?",
                (moment, row["id"]),
            )
            continue
        if sms_transport is None:
            sms_held += 1
            continue
        try:
            sms_transport(row["to_address"], row["body"])
        except Exception as exc:
            failed += 1
            conn.execute(
                "UPDATE outbound_messages SET status='failed', detail=? WHERE id=?",
                (str(exc)[:200], row["id"]),
            )
            continue
        sent += 1
        conn.execute(
            "UPDATE outbound_messages SET status='sent', sent_at=?, detail='' WHERE id=?",
            (moment, row["id"]),
        )
    parts = []
    if sent:
        parts.append(t("mail.sent", count=sent))
    if email_held and sent == 0:
        parts.append(t("mail.noMailer"))
    elif email_held:
        parts.append(t("mail.emailQueued"))
    if sms_held:
        parts.append(t("mail.smsQueued"))
    if failed:
        parts.append(t("mail.failed", count=failed))
    if not parts:
        parts.append(t("mail.nothingDue"))
    return {"sent": sent, "held": email_held + sms_held, "failed": failed, "delivery": " ".join(parts)}


def _smtp_send(settings, message: dict) -> None:
    email = EmailMessage()
    email["From"] = message["from"]
    email["To"] = message["to"]
    email["Subject"] = message["subject"]
    email.set_content(message["body"])
    if message.get("html"):
        email.add_alternative(message["html"], subtype="html")
    if getattr(settings, "smtp_ssl", False):
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=20) as client:
            if settings.smtp_username:
                client.login(settings.smtp_username, settings.smtp_password)
            client.send_message(email)
        return
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as client:
        if settings.smtp_tls:
            client.starttls()
        if settings.smtp_username:
            client.login(settings.smtp_username, settings.smtp_password)
        client.send_message(email)
