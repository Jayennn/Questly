"""Reading one top-up, or the caller's recent ones."""

import uuid

from apps.users.models import User
from apps.wallet.models import TopUp
from config.errors import ErrorCode, ServiceError


def get_top_up(user: User, top_up_id: uuid.UUID) -> TopUp:
    """One top-up, scoped to its owner.

    404 rather than 403 for someone else's row: whether an id exists is not
    something a stranger needs to learn.
    """
    top_up = TopUp.objects.filter(pk=top_up_id, user=user).first()
    if top_up is None:
        raise ServiceError("Top-up not found", 404, code=ErrorCode.TOP_UP_NOT_FOUND)
    return top_up


def get_recent_top_ups(user: User, limit: int = 10) -> list[TopUp]:
    return list(TopUp.objects.filter(user=user)[:limit])
