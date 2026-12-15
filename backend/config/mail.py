"""Transactional email backend using Resend's HTTPS API.

Railway blocks outbound SMTP ports (25, 465, 587) on non-Pro plans, so
transactional mail (OTP verification) is delivered over HTTPS to
`https://api.resend.com/emails` instead of SMTP.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Sequence
from typing import Any

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.mail.backends.base import BaseEmailBackend
from django.core.mail.message import EmailMessage, EmailMultiAlternatives

DEFAULT_RESEND_API_URL = "https://api.resend.com/emails"
DEFAULT_RESEND_TIMEOUT = 10


class ResendDeliveryError(RuntimeError):
    """Raised when Resend rejects or fails to accept an email request."""


class ResendEmailBackend(BaseEmailBackend):
    """Django email backend that sends messages via Resend's HTTPS API."""

    def __init__(
        self,
        *,
        api_key: str = "",
        api_url: str = DEFAULT_RESEND_API_URL,
        timeout: int | float = DEFAULT_RESEND_TIMEOUT,
        fail_silently: bool = False,
        alias: str | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(alias=alias, **kwargs)
        self.api_key = api_key.strip()
        self.api_url = api_url.strip() or DEFAULT_RESEND_API_URL
        self.timeout = timeout
        self.fail_silently = fail_silently
        if not self.api_key:
            raise ImproperlyConfigured(
                "ResendEmailBackend requires a non-empty `api_key` option."
            )

    def send_messages(self, email_messages: Sequence[EmailMessage]) -> int:
        sent = 0
        for message in email_messages:
            if not message.recipients():
                continue
            try:
                self._send_one(message)
            except Exception:
                if not self.fail_silently:
                    raise
            else:
                sent += 1
        return sent

    def _build_payload(self, message: EmailMessage) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "from": message.from_email or settings.DEFAULT_FROM_EMAIL,
            "to": list(message.to),
            "subject": message.subject,
        }
        if message.cc:
            payload["cc"] = list(message.cc)
        if message.bcc:
            payload["bcc"] = list(message.bcc)
        if message.reply_to:
            payload["reply_to"] = list(message.reply_to)

        html_body: str | None = None
        if isinstance(message, EmailMultiAlternatives):
            for alternative in message.alternatives:
                content = getattr(alternative, "content", None)
                mimetype = getattr(alternative, "mimetype", None)
                if mimetype is None and isinstance(alternative, tuple):
                    content, mimetype = alternative
                if mimetype == "text/html" and isinstance(content, str):
                    html_body = content
                    break

        if message.content_subtype == "html":
            payload["html"] = message.body
        else:
            payload["text"] = message.body
            if html_body is not None:
                payload["html"] = html_body

        return payload

    def _send_one(self, message: EmailMessage) -> None:
        body = json.dumps(self._build_payload(message)).encode("utf-8")
        request = urllib.request.Request(
            self.api_url,
            data=body,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "User-Agent": "questly-backend/1.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                status = response.status
                if status < 200 or status >= 300:
                    detail = response.read().decode("utf-8", errors="replace")
                    raise ResendDeliveryError(
                        f"Resend API returned HTTP {status}: {detail}"
                    )
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise ResendDeliveryError(
                f"Resend API returned HTTP {exc.code}: {detail}"
            ) from exc
