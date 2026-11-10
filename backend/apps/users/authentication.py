from typing import Any

from rest_framework import exceptions
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.settings import api_settings

from apps.users.enums import AccountStatus
from apps.users.models import User
from apps.users.tokens import is_token_revoked


class UserJWTAuthentication(JWTAuthentication):
    """Authenticate requests against the project's User model.

    simplejwt resolves users through ``AUTH_USER_MODEL``, which is still
    Django's built-in user. The project authenticates its own ``User`` rows,
    so the lookup is overridden here.
    """

    def get_user(self, validated_token: Any) -> Any:
        if is_token_revoked(validated_token):
            raise exceptions.AuthenticationFailed(
                "Token has been revoked", code="token_revoked"
            )

        try:
            user_id = validated_token[api_settings.USER_ID_CLAIM]
        except KeyError as exc:
            raise InvalidToken(
                "Token contained no recognizable user identification"
            ) from exc

        try:
            user = User.objects.get(**{str(api_settings.USER_ID_FIELD): user_id})
        except User.DoesNotExist as exc:
            raise exceptions.AuthenticationFailed(
                "User not found", code="user_not_found"
            ) from exc

        if user.account_status != AccountStatus.ACTIVE:
            raise exceptions.AuthenticationFailed(
                "Account is not active", code="account_inactive"
            )

        return user
