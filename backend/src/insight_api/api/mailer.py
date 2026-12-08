"""IMAP intake and SMTP delivery for real school mail.

All connection details and credentials come from the environment (see the root
.env.example). Leaving IMAP_HOST empty disables polling; leaving SMTP_HOST empty
makes the send endpoint report a clean error instead of pretending to send.
"""

from __future__ import annotations

import asyncio
import imaplib
import os
import smtplib
import ssl
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from typing import Any

from .. import config
from .errors import sanitize_error
from .ingest import process_event


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def configured() -> dict[str, bool]:
    return {"imap": bool(_env("IMAP_HOST")), "smtp": bool(_env("SMTP_HOST"))}


async def send_email(to: str, subject: str, body: str) -> dict[str, Any]:
    host = _env("SMTP_HOST")
    if not host:
        return {"success": False, "channel": "email", "detail": "SMTP_HOST is not configured"}
    port = int(_env("SMTP_PORT", config.param("mail", "smtp_port", "587")))
    user, password = _env("SMTP_USER"), _env("SMTP_PASSWORD")
    sender = _env("SMTP_FROM", user)
    message = EmailMessage()
    message["From"] = sender
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)

    def _deliver() -> None:
        context = ssl.create_default_context()
        if port == 465:
            with smtplib.SMTP_SSL(host, port, context=context, timeout=30) as client:
                if user:
                    client.login(user, password)
                client.send_message(message)
            return
        with smtplib.SMTP(host, port, timeout=30) as client:
            client.ehlo()
            if _env("SMTP_USE_TLS", "true").lower() in {"1", "true", "yes"}:
                client.starttls(context=context)
                client.ehlo()
            if user:
                client.login(user, password)
            client.send_message(message)

    try:
        await asyncio.to_thread(_deliver)
        return {"success": True, "channel": "email", "detail": "queued by SMTP server"}
    except Exception as exc:  # noqa: BLE001 - boundary: report, never leak credentials
        return {"success": False, "channel": "email", "detail": sanitize_error(exc)}


def _decode_header(value: str | None) -> str:
    if not value:
        return ""
    parts: list[str] = []
    for text, charset in __import__("email.header", fromlist=["decode_header"]).decode_header(value):
        if isinstance(text, bytes):
            parts.append(text.decode(charset or "utf-8", errors="replace"))
        else:
            parts.append(text)
    return " ".join(parts)


def _body_of(message: Any) -> str:
    if message.is_multipart():
        for part in message.walk():
            if part.get_content_type() == "text/plain" and part.get_content_disposition() != "attachment":
                payload = part.get_payload(decode=True) or b""
                return payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        return ""
    payload = message.get_payload(decode=True) or b""
    return payload.decode(message.get_content_charset() or "utf-8", errors="replace")


async def poll_once() -> int:
    host = _env("IMAP_HOST")
    if not host:
        return 0
    port = int(_env("IMAP_PORT", config.param("mail", "imap_port", "993")))
    mailbox = _env("IMAP_MAILBOX", config.param("mail", "mailbox", "INBOX"))
    user, password = _env("IMAP_USER"), _env("IMAP_PASSWORD")

    def _fetch() -> list[tuple[bytes, bytes]]:
        if _env("IMAP_USE_SSL", "true").lower() in {"1", "true", "yes"}:
            client = imaplib.IMAP4_SSL(host, port, timeout=30)
        else:
            client = imaplib.IMAP4(host, port, timeout=30)
        try:
            client.login(user, password)
            client.select(mailbox)
            _status, ids = client.search(None, "UNSEEN")
            messages: list[tuple[bytes, bytes]] = []
            for number in (ids[0].split() if ids and ids[0] else []):
                _ok, data = client.fetch(number, "(RFC822)")
                if data and isinstance(data[0], tuple):
                    messages.append((number, data[0][1]))
                    client.store(number, "+FLAGS", "\\Seen")
            return messages
        finally:
            try:
                client.close()
            finally:
                client.logout()

    try:
        raw_messages = await asyncio.to_thread(_fetch)
    except Exception as exc:  # noqa: BLE001 - a failed poll must not stop the API
        return 0 if not _env("INSIGHT_DEBUG") else _log(sanitize_error(exc))

    count = 0
    for number, raw in raw_messages:
        message = BytesParser(policy=policy.default).parsebytes(raw)
        sender = _decode_header(message.get("From"))
        address = message.get("From") or ""
        if "<" in address and ">" in address:
            address = address.split("<", 1)[1].split(">", 1)[0]
        payload = {
            "source": "email",
            "message_id": str(message.get("Message-ID") or f"imap-{number.decode()}"),
            "from_name": sender.split("<")[0].strip() or sender,
            "from_address": address.strip(),
            "to": [str(message.get("To") or "")],
            "subject": _decode_header(message.get("Subject")),
            "body": _body_of(message),
            "timestamp": message.get("Date"),
        }
        await process_event(payload, "email")
        count += 1
    return count


def _log(message: str) -> int:
    print(f"[mail] {message}", flush=True)
    return 0


async def poll_forever(stop: asyncio.Event) -> None:
    interval = float(os.environ.get("MAIL_POLL_SECONDS", config.param("mail", "poll_seconds", "60")))
    while not stop.is_set():
        try:
            await poll_once()
        except Exception as exc:  # noqa: BLE001 - keep the daemon alive
            print(f"[mail] poll failed: {sanitize_error(exc)}", flush=True)
        try:
            await asyncio.wait_for(stop.wait(), timeout=max(5.0, interval))
        except asyncio.TimeoutError:
            continue
