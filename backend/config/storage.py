"""Private object storage for identity documents.

Three rules, and they are all the same rule: **the object is never reachable
without the API**.

1. The bucket is private. No ACL is set on upload, no object is ever made public,
   and no custom domain is configured — so there is no URL that serves a document
   without a signature.
2. A read is a presigned URL with a short TTL, issued only to the Admin holding
   the review claim, and every issuance is audited.
3. The key is generated in `apps.users.services.documents`, never derived from a
   filename the client supplied. A user-controlled key is a path traversal and a
   collision waiting to happen.

`S3Boto3Storage` rather than a bespoke client because the code path is then the
one a deployment runs: MinIO locally and S3 in production differ in an endpoint,
not in this module.
"""

from typing import Any

from django.conf import settings
from storages.backends.s3 import S3Storage


class KTPStorage(S3Storage):
    """Identity documents. Private, signed reads only."""

    def __init__(self, **params: Any) -> None:
        # Built from settings per instance rather than at class definition, so a
        # test can point this at a different bucket or endpoint without the class
        # having already captured the old values.
        defaults: dict[str, Any] = {
            "bucket_name": settings.KTP_BUCKET_NAME,
            "access_key": settings.AWS_ACCESS_KEY_ID or None,
            "secret_key": settings.AWS_SECRET_ACCESS_KEY or None,
            "endpoint_url": settings.AWS_S3_ENDPOINT_URL or None,
            "region_name": settings.AWS_S3_REGION_NAME,
            "addressing_style": settings.AWS_S3_ADDRESSING_STYLE,
            "signature_version": settings.AWS_S3_SIGNATURE_VERSION,
            # Explicitly None: `public-read` on an identity document is the
            # single worst default in the S3 API, and some client versions still
            # apply it when the setting is absent.
            "default_acl": None,
            "querystring_auth": True,
            "querystring_expire": settings.PRESIGNED_URL_TTL_SECONDS,
            "file_overwrite": False,
            "custom_domain": None,
            # The bucket holds nothing a browser should cache: a signed URL is
            # valid for ten minutes and a CDN copy would outlive it.
            "object_parameters": {
                "CacheControl": "private, no-store",
                "ContentDisposition": "inline",
            },
        }
        defaults.update(params)
        super().__init__(**defaults)


def ktp_storage() -> KTPStorage:
    """One instance per call, so `override_settings` in a test takes effect."""
    return KTPStorage()
