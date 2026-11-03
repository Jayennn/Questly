"""Django settings for Questly's API foundation."""

from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    DJANGO_ALLOWED_HOSTS=(
        list,
        ["localhost", "127.0.0.1", ".ngrok-free.app", ".ngrok.io"],
    ),
    DATABASE_URL=(str, "postgis://questly:questly-local-only@127.0.0.1:5432/questly"),
    TEST_DATABASE_NAME=(str, "questly_test"),
    # Locked product values: the MVP boundary a Guild search may cover, and the
    # longest title a quest may carry.
    SEARCH_RADIUS_KM=(int, 2),
    MAX_QUEST_TITLE_LENGTH=(int, 100),
    ASSIGNMENT_START_GRACE_HOURS=(int, 2),
    AUTO_RELEASE_ENABLED=(bool, True),
    AUTO_RELEASE_HOURS=(int, 24),
    KTP_RETENTION_POLICY=(str, "retain_after_decision"),
    KTP_PENDING_MAX_AGE_HOURS=(int, 168),
    KTP_ORPHAN_MAX_AGE_HOURS=(int, 24),
    REVIEW_CLAIM_TTL_MINUTES=(int, 30),
    JWT_ACCESS_TTL_MINUTES=(int, 60),
    JWT_REFRESH_TTL_DAYS=(int, 30),
    IDEMPOTENCY_TTL_HOURS=(int, 24),
    CURSOR_TTL_HOURS=(int, 24),
    CACHE_URL=(str, ""),
    REDIS_URL=(str, ""),
    # The payment gateway. A sandbox secret is a placeholder in `.env.example`;
    # a real one is never committed to version control.
    XENDIT_SECRET_KEY=(str, ""),
    XENDIT_WEBHOOK_TOKEN=(str, ""),
    # "sandbox" issues deterministic instructions locally; "live" calls the
    # gateway. Nothing else may decide which one runs.
    XENDIT_MODE=(str, "sandbox"),
    XENDIT_REQUEST_TIMEOUT_SECONDS=(int, 10),
    WITHDRAWAL_SUBMIT_TIMEOUT_SECONDS=(int, 10),
    # The bank codes a payout destination may name. Configuration rather than a
    # literal in a serializer, because the list belongs to the gateway.
    GATEWAY_BANK_CODES=(list, ["BCA", "BNI", "BRI", "MANDIRI"]),
)
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.gis",
    "rest_framework",
    "drf_spectacular",
    "apps.accounts",
    "apps.wallet",
    "apps.escrow",
    "apps.quests",
    "apps.chat",
    "apps.gamification",
    "apps.ratings",
    "apps.reports",
    "apps.notifications",
    "apps.audit",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "config.middleware.RequestIdMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# Only the interactive API documentation page renders a template; every API
# response stays JSON. The page loads its Swagger UI assets from a CDN, so no
# static-file pipeline is needed.
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
    }
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": {
        **env.db("DATABASE_URL"),
        "TEST": {"NAME": env("TEST_DATABASE_NAME")},
    }
}

# Cache-backed state — the login lockout now, request throttling later — must be
# shared across worker processes. Django's implicit default is per-process
# locmem, which multiplies any limit by the worker count and is cleared by a
# restart, so the backend is explicit and driven by one URL. CACHE_URL wins;
# REDIS_URL is accepted as the shorter name production already sets. With
# neither set, locmem is the documented single-process fallback. A redis:// URL
# needs the `redis` client installed alongside it, which a deployment that sets
# the URL already ships.
CACHE_FALLBACK_URL = "locmemcache://questly-local"
CACHE_URL = env("CACHE_URL") or env("REDIS_URL") or CACHE_FALLBACK_URL
CACHES = {"default": env.cache("CACHE_URL", default=CACHE_URL)}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ("apps.accounts.permissions.SessionAwareJWTAuthentication",),
    "DEFAULT_PERMISSION_CLASSES": ("apps.accounts.permissions.AccountGate",),
    "EXCEPTION_HANDLER": "config.exceptions.api_exception_handler",
    # The API is JSON only. DRF's default renderer set includes the browsable
    # HTML API, which would answer a browser with `text/html` and break that
    # rule.
    "DEFAULT_RENDERER_CLASSES": ("rest_framework.renderers.JSONRenderer",),
    # The API has one representation, so the Accept header must not decide the
    # response: DRF's default negotiator answers an unsatisfiable Accept with
    # 406, a status the error catalogue does not define.
    "DEFAULT_CONTENT_NEGOTIATION_CLASS": "config.negotiation.JSONOnlyContentNegotiation",
    "DEFAULT_SCHEMA_CLASS": "config.openapi.QuestlyAutoSchema",
}

# The OpenAPI description generated from the views. It documents the routes the
# code actually mounts; the written contract in `docs/` remains authoritative.
SPECTACULAR_SETTINGS = {
    "TITLE": "Questly API",
    "DESCRIPTION": (
        "Hyperlocal paid quest board. Authenticate with `POST /api/auth/login`, "
        "then press Authorize and paste the `access_token`. Mutating endpoints "
        "that move money or change quest state require an `Idempotency-Key` header."
    ),
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    # The schema and its viewer are public documentation, not account actions,
    # so they bypass the account gate that every API endpoint carries.
    "SERVE_PERMISSIONS": ["rest_framework.permissions.AllowAny"],
    "SERVE_AUTHENTICATION": [],
    "COMPONENT_SPLIT_REQUEST": True,
    "SCHEMA_PATH_PREFIX": r"/api",
    "SWAGGER_UI_SETTINGS": {"persistAuthorization": True},
    "TAGS": [
        {"name": "auth", "description": "Authentication and session management"},
        {"name": "users", "description": "User profiles and identity verification status"},
        {
            "name": "wallet",
            "description": ("Wallet balance, transaction ledger, and top-up/withdrawal operations"),
        },
        {
            "name": "quests",
            "description": ("Quest discovery, publication, applications, and lifecycle actions"),
        },
        {"name": "admin", "description": "Administrative review and reconciliation queues"},
        {"name": "payments", "description": "Payment gateway webhooks"},
    ],
}


# The custom user model must be in place before any other app migrates.
AUTH_USER_MODEL = "accounts.User"

# Passwords are hashed with bcrypt using 12 rounds. Django's bcrypt hasher uses
# 12 by default and never truncates silently, so the 72-byte limit is validated
# at the API boundary instead.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.BCryptSHA256PasswordHasher",
]

# Token lifetimes and claims. `SIGNING_KEY` is not set here: simplejwt defaults
# it to `settings.SECRET_KEY`, so restating it would pin the key at import time
# and defeat any later override (such as the test settings generating their own).
ACCESS_TOKEN_TTL = timedelta(minutes=env("JWT_ACCESS_TTL_MINUTES"))
REFRESH_TOKEN_TTL = timedelta(days=env("JWT_REFRESH_TTL_DAYS"))

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": ACCESS_TOKEN_TTL,
    "REFRESH_TOKEN_LIFETIME": REFRESH_TOKEN_TTL,
    "ALGORITHM": "HS256",
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "sub",
    "AUTH_TOKEN_CLASSES": ("rest_framework_simplejwt.tokens.AccessToken",),
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

SEARCH_RADIUS_KM = env("SEARCH_RADIUS_KM")
MAX_QUEST_TITLE_LENGTH = env("MAX_QUEST_TITLE_LENGTH")
ASSIGNMENT_START_GRACE_HOURS = env("ASSIGNMENT_START_GRACE_HOURS")
AUTO_RELEASE_ENABLED = env("AUTO_RELEASE_ENABLED")
AUTO_RELEASE_HOURS = env("AUTO_RELEASE_HOURS")
KTP_RETENTION_POLICY = env("KTP_RETENTION_POLICY")
KTP_PENDING_MAX_AGE_HOURS = env("KTP_PENDING_MAX_AGE_HOURS")
KTP_ORPHAN_MAX_AGE_HOURS = env("KTP_ORPHAN_MAX_AGE_HOURS")
REVIEW_CLAIM_TTL_MINUTES = env("REVIEW_CLAIM_TTL_MINUTES")
IDEMPOTENCY_TTL_HOURS = env("IDEMPOTENCY_TTL_HOURS")
CURSOR_TTL_HOURS = env("CURSOR_TTL_HOURS")
XENDIT_SECRET_KEY = env("XENDIT_SECRET_KEY")
XENDIT_WEBHOOK_TOKEN = env("XENDIT_WEBHOOK_TOKEN")
XENDIT_MODE = env("XENDIT_MODE")
XENDIT_REQUEST_TIMEOUT_SECONDS = env("XENDIT_REQUEST_TIMEOUT_SECONDS")
WITHDRAWAL_SUBMIT_TIMEOUT_SECONDS = env("WITHDRAWAL_SUBMIT_TIMEOUT_SECONDS")
GATEWAY_BANK_CODES: list[str] = env("GATEWAY_BANK_CODES")

# The XP threshold table is configuration rather than an inline literal in logic,
# so a later revision is a configuration change rather than a schema change.
# `level` is the highest threshold reached and `xp_to_next_level` is the next
# threshold minus the earned XP, or null at the top configured level.
LEVEL_XP_THRESHOLDS = {
    1: 0,
    2: 30,
    3: 80,
    4: 150,
    5: 250,
    6: 400,
    7: 600,
    8: 850,
    9: 1150,
    10: 1500,
}

AWS_S3_ENDPOINT_URL = env("AWS_S3_ENDPOINT_URL", default="http://127.0.0.1:9000")
AWS_ACCESS_KEY_ID = env("AWS_ACCESS_KEY_ID", default="local-development-only")
AWS_SECRET_ACCESS_KEY = env("AWS_SECRET_ACCESS_KEY", default="local-development-only")
AWS_STORAGE_BUCKET_NAME = env("AWS_STORAGE_BUCKET_NAME", default="questly-private")
AWS_S3_REGION_NAME = env("AWS_S3_REGION_NAME", default="us-east-1")
AWS_S3_USE_SSL = env("AWS_S3_USE_SSL", default=False)
AWS_QUERYSTRING_AUTH = env("AWS_QUERYSTRING_AUTH", default=True)
