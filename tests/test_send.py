from __future__ import annotations

import smtplib
import ssl
from datetime import date
from email.message import EmailMessage
from typing import Any

from morning_signal.config import SmtpSettings
from morning_signal.models import Briefing
from morning_signal.render import render
from morning_signal.send import build_message, send
from tests.conftest import valid_briefing_dict

SETTINGS = SmtpSettings(user="bot@example.com", app_password="pw", recipient="you@example.com")


class FakeSMTP:
    instances: list[FakeSMTP] = []  # noqa: RUF012

    def __init__(self, host: str, port: int, context: ssl.SSLContext) -> None:
        self.host, self.port = host, port
        self.logged_in: tuple[str, str] | None = None
        self.sent: list[EmailMessage] = []
        FakeSMTP.instances.append(self)

    def __enter__(self) -> FakeSMTP:
        return self

    def __exit__(self, *exc: Any) -> None:
        return None

    def login(self, user: str, password: str) -> None:
        self.logged_in = (user, password)

    def send_message(self, msg: EmailMessage) -> None:
        self.sent.append(msg)


def _email() -> Any:
    return render(Briefing.model_validate(valid_briefing_dict()), date(2026, 3, 10), 5)


def test_message_is_multipart_alternative() -> None:
    msg = build_message(_email(), SETTINGS)
    assert msg["To"] == "you@example.com"
    assert msg["Subject"].startswith("☀️ ")
    assert [p.get_content_type() for p in msg.iter_parts()] == ["text/plain", "text/html"]


def test_send_uses_gmail_ssl_and_logs_in() -> None:
    FakeSMTP.instances.clear()

    def factory(host: str, port: int, ctx: ssl.SSLContext) -> smtplib.SMTP:
        return FakeSMTP(host, port, ctx)  # type: ignore[return-value]

    send(_email(), SETTINGS, factory)
    smtp = FakeSMTP.instances[0]
    assert (smtp.host, smtp.port) == ("smtp.gmail.com", 465)
    assert smtp.logged_in == ("bot@example.com", "pw")
    assert len(smtp.sent) == 1
