from typing import Any, cast

from django.utils import timezone
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken, Token
from rest_framework_simplejwt.utils import datetime_from_epoch

from apps.users.models import RevokedToken, User


def issue_tokens(user: User) -> dict[str, str]:
    """Return a fresh access/refresh pair for ``user``."""
    refresh = RefreshToken.for_user(cast(Any, user))
    return {
        "access": str(refresh.access_token),
        "refresh": str(refresh),
    }


def is_token_revoked(token: Any) -> bool:
    """Whether ``token`` was logged out before its natural expiry."""
    jti = token.get(api_settings.JTI_CLAIM)
    if jti is None:
        return False
    return RevokedToken.objects.filter(jti=jti).exists()


def revoke_token(token: Token) -> None:
    """Record ``token`` as revoked and drop entries that expired on their own."""
    jti_claim = str(api_settings.JTI_CLAIM)
    type_claim = str(api_settings.TOKEN_TYPE_CLAIM)

    RevokedToken.objects.get_or_create(
        jti=str(token[jti_claim]),
        defaults={
            "token_type": str(token[type_claim]),
            "expires_at": datetime_from_epoch(cast(float, token["exp"])),
        },
    )
    RevokedToken.objects.filter(expires_at__lt=timezone.now()).delete()
