"""Sends email with Resend (https://resend.com/docs/api-reference/emails).

Only gift vouchers' emails, for now. The API key is secret and is sent only
in the Authorization header. Nothing here logs an address, a subject or a
body: a voucher's email holds its code.
"""

import logging

import httpx2

logger = logging.getLogger("veloraug.mailer")

RESEND_URL = "https://api.resend.com"
TIMEOUT_SECONDS = 15


class MailError(Exception):
    """The email wasn't accepted. Only a short reason, never the email."""


class Mailer:
    def __init__(
        self,
        api_key: str,
        sender: str,
        *,
        transport: httpx2.BaseTransport | None = None,
        timeout: float = TIMEOUT_SECONDS,
    ) -> None:
        if not api_key.strip():
            raise ValueError("The Resend API key is empty")
        self.sender = sender
        self._client = httpx2.Client(
            base_url=RESEND_URL,
            headers={
                "Authorization": f"Bearer {api_key.strip()}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            timeout=timeout,
            transport=transport,
            follow_redirects=False,
        )

    def close(self) -> None:
        self._client.close()

    def send(
        self, *, to: str, subject: str, text: str, html: str, idempotency_key: str
    ) -> str:
        """Sends one email. Answers Resend's ID for it. The same key within a
        day sends it once, however often it is asked."""
        try:
            response = self._client.post(
                "/emails",
                json={
                    "from": self.sender,
                    "to": [to],
                    "subject": subject,
                    "text": text,
                    "html": html,
                },
                headers={"Idempotency-Key": idempotency_key},
            )
        except httpx2.HTTPError as error:
            raise MailError(type(error).__name__) from None
        if response.status_code != 200:
            raise MailError(f"HTTP {response.status_code}")
        try:
            email_id = response.json()["id"]
        except (ValueError, KeyError, TypeError):
            raise MailError("no id") from None
        if not isinstance(email_id, str):
            raise MailError("no id")
        return email_id
