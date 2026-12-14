"""Profile reads and writes, and the account listing."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, cast

from django.core.paginator import EmptyPage, Paginator
from django.db import IntegrityError, transaction
from django.db.models import Q

from apps.users.enums import AccountStatus, VerificationStatus
from apps.users.models import User
from apps.users.serializers import ProfileUpdateSerializer
from config.errors import ErrorCode, ServiceError

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


@dataclass(frozen=True)
class AccountPage:
    users: list[User]
    total: int
    page: int
    page_size: int

    @property
    def total_pages(self) -> int:
        """How many pages `total` fills.

        Derived here rather than in a view so the admin listing can answer with
        the same envelope every other admin listing uses (`total_pages`), while
        the public listing keeps the shape it already had.
        """
        return (self.total + self.page_size - 1) // self.page_size


def update_profile(
    user: User,
    data: Mapping[str, Any],
    *,
    partial: bool,
) -> User:
    """Update the caller's own profile.

    A non-editable field is refused rather than ignored: DRF drops unknown keys
    silently, so an attempt to change the login identifier would otherwise look
    like a successful update that changed nothing.
    """
    serializer = ProfileUpdateSerializer(user, data=data, partial=partial)
    if not serializer.is_valid():
        raise ServiceError(
            "Profile update failed",
            400,
            cast(Any, serializer.errors),
            code=ErrorCode.VALIDATION_ERROR,
        )

    validated = cast(dict[str, Any], serializer.validated_data)
    username = validated.get("username")
    if (
        username is not None
        and User.objects.filter(username__iexact=username).exclude(pk=user.pk).exists()
    ):
        raise ServiceError(
            "This username is already taken",
            409,
            {"username": ["is already taken"]},
            code=ErrorCode.USERNAME_TAKEN,
        )

    try:
        with transaction.atomic():
            return cast(User, serializer.save())
    except IntegrityError as exc:
        # The check above and the write are not one statement. A concurrent
        # claim of the same name lands on the case-insensitive constraint, and
        # that is the same refusal, not a 500.
        if (
            User.objects.filter(username__iexact=username or "")
            .exclude(pk=user.pk)
            .exists()
        ):
            raise ServiceError(
                "This username is already taken",
                409,
                {"username": ["is already taken"]},
                code=ErrorCode.USERNAME_TAKEN,
            ) from exc
        raise


def list_accounts(params: Mapping[str, Any]) -> AccountPage:
    """List accounts, paginated, with optional filters.

    The listing exposes contact details, so it is authenticated-only and
    bounded. Filters exist because the useful questions ("which accounts are
    verified?", "which are banned?") are otherwise answered by paging through
    everything.
    """
    verification_status = params.get("verification_status")
    account_status = params.get("account_status")
    search = params.get("search")

    # An unrecognised value would otherwise filter to nothing and read as
    # "no such account" rather than "no such status".
    if verification_status and verification_status not in VerificationStatus.values:
        raise ServiceError(
            "Unknown verification_status",
            400,
            {"verification_status": [f"must be one of {VerificationStatus.values}"]},
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        )
    if account_status and account_status not in AccountStatus.values:
        raise ServiceError(
            "Unknown account_status",
            400,
            {"account_status": [f"must be one of {AccountStatus.values}"]},
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        )

    queryset = User.objects.all().order_by("created_at", "id")
    if verification_status:
        queryset = queryset.filter(verification_status=verification_status)
    if account_status:
        queryset = queryset.filter(account_status=account_status)
    if search:
        queryset = queryset.filter(
            Q(username__icontains=search) | Q(email__icontains=search)
        )

    page_number = _positive_int(params.get("page"), "page", 1)
    requested_size = _positive_int(
        params.get("page_size"), "page_size", DEFAULT_PAGE_SIZE
    )
    page_size = min(requested_size, MAX_PAGE_SIZE)

    paginator = Paginator(queryset, page_size)
    try:
        page = paginator.page(page_number)
    except EmptyPage:
        # A page past the end is a client error, not an empty success: the
        # caller asked for something that does not exist.
        raise ServiceError(
            "Page out of range", 404, code=ErrorCode.PAGE_OUT_OF_RANGE
        ) from None

    return AccountPage(
        users=list(page.object_list),
        total=paginator.count,
        page=page_number,
        page_size=page_size,
    )


def _positive_int(raw: Any, field: str, default: int) -> int:
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ServiceError(
            "Invalid query parameters",
            400,
            {field: ["must be an integer"]},
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        ) from None
    if value < 1:
        raise ServiceError(
            "Invalid query parameters",
            400,
            {field: ["must be at least 1"]},
            code=ErrorCode.INVALID_QUERY_PARAMETERS,
        )
    return value
