"""Gmail SMTP over SSL (smtp.gmail.com:465) with an App Password."""

from __future__ import annotations

import smtplib
import ssl
from collections.abc import Callable
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from morning_signal.config import SmtpSettings
from morning_signal.render import RenderedEmail

SmtpFactory = Callable[[str, int, ssl.SSLContext], smtplib.SMTP]


def _default_factory(host: str, port: int, context: ssl.SSLContext) -> smtplib.SMTP:
    return smtplib.SMTP_SSL(host, port, context=context, timeout=30)


def build_message(email: RenderedEmail, settings: SmtpSettings) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = email.subject
    msg["From"] = f"Morning Signal <{settings.user}>"
    msg["To"] = settings.recipient
    msg["Date"] = formatdate(localtime=False)
    msg["Message-ID"] = make_msgid(domain="morning-signal.local")
    msg.set_content(email.text)
    msg.add_alternative(email.html, subtype="html")
    return msg


def send(email: RenderedEmail, settings: SmtpSettings, factory: SmtpFactory | None = None) -> None:
    factory = factory or _default_factory
    msg = build_message(email, settings)
    with factory(settings.host, settings.port, ssl.create_default_context()) as smtp:
        smtp.login(settings.user, settings.app_password)
        smtp.send_message(msg)
