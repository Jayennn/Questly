"""Structured logging: one JSON object per line, with the request id on every one.

Why JSON rather than Django's default `"level logger: message"`:

- **A log line is data.** The sweeps already write counts ("released 3
  assignments"), the ledger writes refusals, and the gateway writes callbacks. A
  deployment reading those needs to filter by `level` and group by `request_id`,
  and a format a program can parse is the only one that survives a message
  containing a newline or a colon.
- **journald and a log shipper both take it.** `deploy/` captures stdout into the
  journal; a JSON line stays one record there and becomes one document in any
  aggregator, with no second parser to write.
- **A fixed key set is a contract.** `time`, `level`, `logger`, `message`,
  `request_id`, and `extra` for anything a call site adds. A new field cannot
  silently collide with the message text.

## What must never appear in a line

The formatter redacts, because a log is the one place a secret outlives its
request. Three classes, and each has already been a real leak somewhere:

- **Bearer tokens and JWTs.** `Authorization` headers are not logged anywhere in
  this project, but a URL with a presigned signature in it can reach a message
  through `logger.info("... %s", url)`.
- **Passwords and API keys**, in `key=value` or `key: value` form.
- **Identity numbers.** A NIK is 16 digits; a bank account number is 10-16. Both
  are PII and neither belongs in a log line, so a 16-digit run is replaced
  wholesale.

The redaction is a net, not the policy. The policy is that a call site does not
pass these values to a logger at all — this exists for the message that slips
through, because the alternative is finding out from a customer.
"""

import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

from config.request_context import current_request_id

# Long, structured tokens first: a JWT contains dots and base64url characters, so
# matching it before the generic `key=value` rule keeps its parts from being
# half-redacted.
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*")
_BEARER = re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9._~+/=-]+")
_SECRET_PAIR = re.compile(
    # Single-quoted raw string: a double quote needs no escape here, and an
    # escaped one inside `r"..."` would be a literal backslash followed by a
    # quote — which silently matches nothing.
    r"(?i)\b("
    r"password|passwd|token|secret|api[_-]?key|authorization|signature"
    # Identity and account numbers arrive as *keys* in a webhook body — the
    # Xendit callback logs its whole payload — so the key name is the only thing
    # that identifies them. A 16-digit run is caught by the rule below; these
    # catch the shorter account numbers and the named fields.
    r"|account[_-]?number|id[_-]?number|nik|card[_-]?number|bank[_-]?account"
    # The key may be quoted, because a logged dict renders as
    # `{'account_number': '123'}` and that is the shape the callback writes.
    r""")(['"]?\s*[:=]\s*)(['"]?[^\s,;'"}]+['"]?)"""
)
# 16 digits with nothing word-like on either side. A NIK, a card number, a bank
# account: all the same shape and none of them a log's business.
_SIXTEEN_DIGITS = re.compile(r"(?<![0-9A-Za-z])\d{16}(?![0-9A-Za-z])")

REDACTED = "[redacted]"

# A log line is read by a person and stored by a machine; neither wants an
# attacker-controlled body pasted whole into the journal. The Xendit callback logs
# its payload, and that endpoint is unauthenticated, so an 8 KB body is a line a
# reader has to scroll past to find the next event.
_MAX_MESSAGE = 2000


def redact(text: str) -> str:
    """Replace the values that must not reach a log file."""
    text = _JWT.sub("[redacted-jwt]", text)
    text = _BEARER.sub(lambda m: f"{m.group(1)} {REDACTED}", text)
    text = _SECRET_PAIR.sub(lambda m: f"{m.group(1)}{m.group(2)}{REDACTED}", text)
    return _SIXTEEN_DIGITS.sub("[redacted-number]", text)


class RequestIDFilter(logging.Filter):
    """Put the current request's id on the record.

    A filter rather than a formatter concern because the value has to be on the
    record for anything downstream — a handler writing to a file, a test asserting
    the correlation — not only in the rendered line.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        # The contextvar is the normal source. The fallback is for the log lines
        # Django writes *above* the middleware — `django.request`'s "Unauthorized:
        # /path" is emitted after the middleware chain has returned, so by then
        # the binding is gone. Django attaches the request to the record, and the
        # middleware put the id on it, so the summary line keeps the id too.
        record.request_id = (
            current_request_id()
            or getattr(getattr(record, "request", None), "request_id", "")
            or "-"
        )
        return True


class JsonFormatter(logging.Formatter):
    """One JSON object per record.

    `extra` fields a call site adds land under `extra` rather than at the top
    level, so a message can never overwrite `level` or `request_id`. Values are
    coerced to JSON-safe types rather than dropped: a logged `Decimal` or a model
    instance is information, and `str()` of it is what a reader wants anyway.
    """

    # Keys the format string owns. Anything else a call site added is `extra`.
    _RESERVED = frozenset(
        {
            "args",
            "asctime",
            "created",
            "exc_info",
            "exc_text",
            "filename",
            "funcName",
            "levelname",
            "levelno",
            "lineno",
            "message",
            "module",
            "msecs",
            "msg",
            "name",
            "pathname",
            "process",
            "processName",
            "relativeCreated",
            "request_id",
            "stack_info",
            "taskName",
            "thread",
            "threadName",
        }
    )

    def format(self, record: logging.LogRecord) -> str:
        message = redact(record.getMessage())
        if len(message) > _MAX_MESSAGE:
            # Truncated after redaction, so a cut cannot split a token in half
            # and leave the remainder looking like ordinary text.
            message = f"{message[:_MAX_MESSAGE]}…[truncated]"

        payload: dict[str, Any] = {
            # ISO 8601 with an offset, so a line from a container in another time
            # zone is still orderable against the database's timestamps.
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
            "logger": record.name,
            "message": message,
            "request_id": getattr(record, "request_id", "-"),
        }

        extra = {
            key: value
            for key, value in vars(record).items()
            if key not in self._RESERVED and not key.startswith("_")
        }
        if extra:
            payload["extra"] = {
                key: redact(value) if isinstance(value, str) else _jsonable(value)
                for key, value in extra.items()
            }

        if record.exc_info:
            # The traceback can carry a value the message does not — an exception
            # raised with a NIK in its text — so it goes through `redact` too.
            payload["exception"] = redact(self.formatException(record.exc_info))

        if record.stack_info:
            payload["stack"] = redact(self.formatStack(record.stack_info))

        return json.dumps(payload, ensure_ascii=False, default=str)


def _jsonable(value: Any) -> Any:
    """A value `json.dumps` can serialise without `default=str` doing it later."""
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)
