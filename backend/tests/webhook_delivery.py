"""Signed callback delivery, shared by both webhook suites.

Callbacks arrive in two directions and are proven by two suites — money in, and
money out — and both must sign the exact bytes they send, because the adapter
verifies a signature over the raw body rather than over a parsed one. The signer
therefore lives here once, so the two suites cannot drift apart, and the secret is
read from the same settings module the adapter reads so a test can never sign with
a value the running configuration would reject.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from django.conf import settings
from django.test import Client

from apps.wallet.providers.base import sign

# The same value `config/settings/test.py` gives the adapter, read from there so
# the signer and the verifier cannot drift apart.
SECRET = settings.XENDIT_SECRET_KEY


def now_timestamp() -> str:
    """Return the current UTC UNIX timestamp as a string."""
    return str(int(datetime.now(tz=UTC).timestamp()))


def post_signed(
    client: Client,
    url: str,
    payload: dict[str, Any],
    *,
    timestamp: str | None = None,
) -> Any:
    """POST a signed callback the way a provider would.

    The signature covers the exact bytes sent, so the body is serialised once and
    reused for both signing and transmission — the same discipline the adapter
    depends on.
    """
    raw = json.dumps(payload).encode()
    ts = timestamp if timestamp is not None else now_timestamp()
    return client.post(
        url,
        data=raw,
        content_type="application/json",
        headers={
            "X-Callback-Signature": sign(SECRET, timestamp=ts, raw_body=raw),
            "X-Callback-Timestamp": ts,
        },
    )
