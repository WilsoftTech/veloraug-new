"""A correlation ID for every request: Phase 7 of docs/ai-search/.

Each request gets one ID. It is returned as the X-Request-Id response header,
and every audit event logged while the request is handled carries it as
`request_id`, so one search's events (and its budget or circuit events) can
be found together in the logs, and a viewer's report can be matched to them.

The ID is the request's own X-Request-Id when it is a safe token, else
Cloudflare's CF-Ray (so a request can also be found in Cloudflare's logs),
else a new random one. A header that isn't a plain token of 8 to 64 letters,
digits, dots, dashes and underscores is ignored, so nothing a client sends
can break a log line or smuggle text into it.

The ID is held in a context variable. Starlette copies the context into the
thread that runs a synchronous route, so code anywhere in the request sees
it without passing it along.
"""

import re
import uuid
from contextvars import ContextVar

HEADER = "X-Request-Id"
_SAFE = re.compile(r"[A-Za-z0-9._-]{8,64}")

_current: ContextVar[str | None] = ContextVar("veloraug_request_id", default=None)


def current() -> str | None:
    """The request being handled's ID, or None outside a request."""
    return _current.get()


def is_safe(value: object) -> bool:
    return isinstance(value, str) and _SAFE.fullmatch(value) is not None


def choose(headers: dict[bytes, bytes]) -> str:
    for name in (b"x-request-id", b"cf-ray"):
        raw = headers.get(name)
        if raw is None:
            continue
        value = raw.decode("latin-1")
        if is_safe(value):
            return value
    return uuid.uuid4().hex


class RequestIds:
    """ASGI middleware: sets the ID for the request and returns it."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = choose(dict(scope.get("headers") or ()))
        token = _current.set(request_id)

        async def send_with_id(message):
            if message["type"] == "http.response.start":
                headers = [
                    (k, v)
                    for k, v in message.get("headers", [])
                    if k.lower() != b"x-request-id"
                ]
                headers.append((b"x-request-id", request_id.encode("latin-1")))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            _current.reset(token)
