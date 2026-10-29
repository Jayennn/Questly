"""Test settings keep the production PostGIS stack and use a dedicated database."""

import secrets

from .base import *  # noqa: F403

DEBUG = False

# A local disposable key, long enough for the JWT HMAC algorithm. Production
# reads its real secret from the environment; it is never committed. simplejwt
# takes `SIGNING_KEY` from `settings.SECRET_KEY`, so this one assignment is all
# the JWT needs too.
SECRET_KEY = secrets.token_urlsafe(48)

# A fixed, obviously-fake gateway secret so a test can sign a callback and the
# adapter can verify it. Not a credential: it is generated for the test settings
# only and never reaches a deployment.
XENDIT_SECRET_KEY = "test-only-sandbox-secret"
XENDIT_WEBHOOK_TOKEN = "test-webhook-token-only"
XENDIT_MODE = "sandbox"
XENDIT_REQUEST_TIMEOUT_SECONDS = 10
