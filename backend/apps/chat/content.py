"""Moderation runs before the write transaction. No provider calls by default."""

import base64
import json
import logging
import re
from datetime import timedelta
from http.client import HTTPException
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import UploadedFile
from django.utils import timezone

from apps.quests.services.evidence import ValidatedEvidence, decode_photo
from config.errors import ErrorCode, ServiceError
from config.storage import evidence_storage

from .models import Message

logger = logging.getLogger(__name__)
MAX_BYTES = 5 * 1024 * 1024
PROHIBITED = re.compile(
    r"\b(jual (narkoba|sabu|senjata api)|buy cocaine|sell cocaine|"
    r"i will kill you|akan kubunuh|kirim kode otp|send me your otp)\b",
    re.IGNORECASE,
)


def decode(upload: UploadedFile) -> ValidatedEvidence:
    if upload.size is not None and upload.size > MAX_BYTES:
        raise ServiceError("Image exceeds 5 MB", 413, code=ErrorCode.FILE_TOO_LARGE)
    try:
        return decode_photo(upload, max_bytes=MAX_BYTES)
    except ServiceError as exc:
        if exc.status_code == 413:
            raise ServiceError(
                "Image exceeds 5 MB", 413, code=ErrorCode.FILE_TOO_LARGE
            ) from exc
        raise ServiceError(
            "Invalid chat image", 415, code=ErrorCode.UNSUPPORTED_FILE_TYPE
        ) from exc


def flagged(body: str, image: bytes | None, mime: str) -> bool | None:
    """None means unavailable. Never include chat content in logs or errors."""
    if not settings.CHAT_MODERATION_API_KEY:
        return None
    inputs = []
    if body:
        inputs.append({"type": "text", "text": body})
    if image:
        encoded = base64.b64encode(image).decode("ascii")
        inputs.append(
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{encoded}"}}
        )
    request = Request(
        "https://api.openai.com/v1/moderations",
        data=json.dumps({"model": "omni-moderation-latest", "input": inputs}).encode(),
        headers={
            "Authorization": f"Bearer {settings.CHAT_MODERATION_API_KEY}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urlopen(request, timeout=2) as response:
            decision = json.load(response)["results"][0]["flagged"]
        return decision if isinstance(decision, bool) else None
    except (OSError, HTTPException, ValueError, TypeError, KeyError, IndexError):
        logger.warning("Chat moderation unavailable")
        return None


def assess(body: str, image: ValidatedEvidence | None) -> tuple[str, str]:
    decision = flagged(
        body, image.data if image else None, image.content_type if image else ""
    )
    if decision or (decision is None and PROHIBITED.search(" ".join(body.split()))):
        raise ServiceError(
            "Content prohibited",
            422,
            {"body" if body else "file": ["prohibited"]},
            code=ErrorCode.CONTENT_PROHIBITED,
        )
    if decision is not None:
        return "approved", "openai_moderation"
    if image:
        if not settings.IMAGE_MODERATION_SIMULATION:
            raise ServiceError(
                "Image review unavailable", 503, code=ErrorCode.DEPENDENCY_UNAVAILABLE
            )
        return "pending", "simulated_image_review"
    return "approved", "keyword_fallback"


def store(key: str, image: ValidatedEvidence) -> str:
    try:
        return evidence_storage().save(key, ContentFile(image.data))
    except Exception as exc:
        raise ServiceError(
            "Storage unavailable", 503, code=ErrorCode.STORAGE_UNAVAILABLE
        ) from exc


def delete(key: str) -> None:
    try:
        evidence_storage().delete(key)
    except Exception:
        logger.warning("Chat attachment deletion deferred to the orphan sweep")


def orphan_objects() -> list[str]:
    cutoff = timezone.now() - timedelta(hours=settings.ORPHAN_OBJECT_MAX_AGE_HOURS)
    referenced = set(
        Message.objects.exclude(object_key="").values_list("object_key", flat=True)
    )
    return [
        item.key
        for item in evidence_storage().bucket.objects.filter(Prefix="chat/")
        if item.last_modified <= cutoff and item.key not in referenced
    ]


def purge_orphans() -> list[str]:
    keys = orphan_objects()
    for key in keys:
        evidence_storage().delete(key)
    return keys
