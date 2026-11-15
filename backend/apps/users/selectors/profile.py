"""Reads of an account, as one viewer may see it."""

import uuid

from apps.users.models import User
from config.errors import ServiceError


def read_public_profile(viewer: User, user_id: uuid.UUID) -> User:
    """Another account's public profile.

    The caller's own id is refused so that email and phone stay readable from
    exactly one place.
    """
    if user_id == viewer.id:
        raise ServiceError("Use the profile endpoint for your own account", 404)

    user = User.objects.filter(id=user_id).first()
    if user is None:
        raise ServiceError("User not found", 404)

    return user
