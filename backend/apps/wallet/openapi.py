"""OpenAPI documentation extensions for wallet and payment views.

Provides schema annotations for wallet balance retrieval, ledger transactions,
top-up creation and status checks, withdrawal requests and listings,
payment gateway webhooks, and administrative withdrawal reconciliation.
"""

from __future__ import annotations

from django.conf import settings
from drf_spectacular.extensions import OpenApiViewExtension
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiParameter,
    extend_schema,
    extend_schema_view,
    inline_serializer,
)
from rest_framework import serializers
from rest_framework.views import APIView

from apps.wallet import reconciliation
from apps.wallet.models import Direction, EventType, WithdrawalStatus
from apps.wallet.serializers import (
    TopUpRequestSerializer,
    WithdrawalRequestSerializer,
)
from config.openapi import (
    CURSOR_PAGINATION_PARAMETERS,
    PAGE_PAGINATION_PARAMETERS,
    STANDARD_ERROR_RESPONSES,
)


class WalletDetailViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for retrieving wallet balance and summary."""

    target_class = "apps.wallet.views.WalletDetailView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            get=extend_schema(
                operation_id="wallet_detail",
                summary="Retrieve wallet summary",
                description=(
                    "Retrieve the authenticated user's wallet balances "
                    "(available, held, and total) derived from the append-only ledger."
                ),
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class WalletTransactionsViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for browsing ledger transactions."""

    target_class = "apps.wallet.views.WalletTransactionsView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            get=extend_schema(
                operation_id="wallet_transactions_list",
                summary="List ledger transactions",
                description=(
                    "Retrieve a cursor-paginated list of ledger entries and associated transaction "
                    "events for the authenticated user's wallet."
                ),
                parameters=[
                    OpenApiParameter(
                        name="account_code",
                        type=str,
                        location=OpenApiParameter.QUERY,
                        description=(
                            "Filter by ledger account code (e.g. USER_AVAILABLE, USER_HELD)."
                        ),
                    ),
                    OpenApiParameter(
                        name="event_type",
                        type=str,
                        location=OpenApiParameter.QUERY,
                        description="Filter by comma-separated transaction event types.",
                        enum=list(EventType.values),
                    ),
                    OpenApiParameter(
                        name="direction",
                        type=str,
                        location=OpenApiParameter.QUERY,
                        enum=list(Direction.values),
                        description="Filter by entry direction (debit or credit).",
                    ),
                    OpenApiParameter(
                        name="quest_id",
                        type=OpenApiTypes.UUID,
                        location=OpenApiParameter.QUERY,
                        description="Filter entries associated with a specific quest identifier.",
                    ),
                    OpenApiParameter(
                        name="created_from",
                        type=str,
                        location=OpenApiParameter.QUERY,
                        description="Filter entries created on or after this ISO 8601 timestamp.",
                    ),
                    OpenApiParameter(
                        name="created_to",
                        type=str,
                        location=OpenApiParameter.QUERY,
                        description="Filter entries created on or before this ISO 8601 timestamp.",
                    ),
                    *CURSOR_PAGINATION_PARAMETERS,
                ],
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class TopUpCreateViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for creating wallet top-up requests."""

    target_class = "apps.wallet.views.TopUpCreateView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            post=extend_schema(
                operation_id="wallet_topup_create",
                summary="Create top-up request",
                description=(
                    "Initiate a wallet balance top-up via an external payment method. "
                    "Requires an Idempotency-Key header."
                ),
                request=TopUpRequestSerializer,
                responses={
                    201: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class TopUpDetailViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for retrieving top-up payment status."""

    target_class = "apps.wallet.views.TopUpDetailView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            get=extend_schema(
                operation_id="wallet_topup_retrieve",
                summary="Retrieve top-up status",
                description=(
                    "Retrieve payment details and checkout status for a pending or completed "
                    "wallet top-up."
                ),
                parameters=[
                    OpenApiParameter(
                        name="payment_id",
                        type=str,
                        location=OpenApiParameter.PATH,
                        description="Payment transaction identifier.",
                    ),
                ],
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class WithdrawCreateViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for requesting fund withdrawals."""

    target_class = "apps.wallet.views.WithdrawCreateView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            post=extend_schema(
                operation_id="wallet_withdraw_create",
                summary="Request withdrawal",
                description=(
                    "Request disbursement of available wallet funds to an Indonesian bank account. "
                    "Requires an Idempotency-Key header."
                ),
                request=WithdrawalRequestSerializer,
                responses={
                    202: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class WithdrawalListViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for listing user withdrawal requests."""

    target_class = "apps.wallet.views.WithdrawalListView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            get=extend_schema(
                operation_id="wallet_withdrawals_list",
                summary="List user withdrawals",
                description=(
                    "Retrieve a cursor-paginated list of past withdrawal requests for the "
                    "authenticated user."
                ),
                parameters=[
                    OpenApiParameter(
                        name="status",
                        type=str,
                        location=OpenApiParameter.QUERY,
                        enum=list(WithdrawalStatus.values),
                        description="Filter by withdrawal processing status.",
                    ),
                    *CURSOR_PAGINATION_PARAMETERS,
                ],
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class TopUpWebhookViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for incoming top-up payment gateway webhooks."""

    target_class = "apps.wallet.views.TopUpWebhookView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            post=extend_schema(
                operation_id="payments_topup_webhook",
                summary="Process top-up webhook",
                description=(
                    "Receive and verify signed payment gateway callbacks for wallet top-up "
                    "transactions."
                ),
                request=OpenApiTypes.OBJECT,
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
                auth=[],
            )
        )(Decorated)


class PayoutWebhookViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for incoming payout disbursement gateway webhooks."""

    target_class = "apps.wallet.views.PayoutWebhookView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            post=extend_schema(
                operation_id="payments_payout_webhook",
                summary="Process payout webhook",
                description=(
                    "Receive and verify signed payment gateway callbacks for withdrawal "
                    "disbursements."
                ),
                request=OpenApiTypes.OBJECT,
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
                auth=[],
            )
        )(Decorated)


class AdminWithdrawalQueueViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for the administrative withdrawal reconciliation queue."""

    target_class = "apps.wallet.views.AdminWithdrawalQueueView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            get=extend_schema(
                operation_id="admin_withdrawals_list",
                summary="List withdrawal reconciliation queue",
                description=(
                    "Retrieve the paginated queue of stalled or disputed withdrawal disbursements "
                    "requiring administrative reconciliation."
                ),
                parameters=[
                    OpenApiParameter(
                        name="status",
                        type=str,
                        location=OpenApiParameter.QUERY,
                        enum=list(WithdrawalStatus.values),
                        description="Filter by withdrawal processing status.",
                    ),
                    OpenApiParameter(
                        name="bank_code",
                        type=str,
                        location=OpenApiParameter.QUERY,
                        enum=list(getattr(settings, "GATEWAY_BANK_CODES", ())),
                        description="Filter by Indonesian bank routing code.",
                    ),
                    OpenApiParameter(
                        name="requested_from",
                        type=str,
                        location=OpenApiParameter.QUERY,
                        description=(
                            "Filter withdrawals requested on or after this ISO 8601 timestamp."
                        ),
                    ),
                    OpenApiParameter(
                        name="requested_to",
                        type=str,
                        location=OpenApiParameter.QUERY,
                        description=(
                            "Filter withdrawals requested on or before this ISO 8601 timestamp."
                        ),
                    ),
                    OpenApiParameter(
                        name="sort",
                        type=str,
                        location=OpenApiParameter.QUERY,
                        enum=["requested_at", "-requested_at"],
                        description="Ordering field and direction.",
                    ),
                    *PAGE_PAGINATION_PARAMETERS,
                ],
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)


class AdminWithdrawalReconcileViewExtension(OpenApiViewExtension):
    """OpenAPI schema extension for manual administrative withdrawal reconciliation."""

    target_class = "apps.wallet.views.AdminWithdrawalReconcileView"

    def view_replacement(self) -> type[APIView]:
        """Return the decorated view subclass for schema generation."""

        class Decorated(self.target):  # type: ignore[name-defined]
            pass

        return extend_schema_view(
            post=extend_schema(
                operation_id="admin_withdrawals_reconcile",
                summary="Reconcile withdrawal outcome",
                description=(
                    "Record an administrative reconciliation decision for a stalled or disputed "
                    "withdrawal disbursement."
                ),
                parameters=[
                    OpenApiParameter(
                        name="withdrawal_id",
                        type=OpenApiTypes.UUID,
                        location=OpenApiParameter.PATH,
                        description="Unique withdrawal identifier.",
                    ),
                ],
                request=inline_serializer(
                    "WithdrawalReconcileRequest",
                    fields={
                        "outcome": serializers.ChoiceField(choices=list(reconciliation.OUTCOMES)),
                        "note": serializers.CharField(min_length=10, max_length=500),
                        "provider_evidence_reference": serializers.CharField(
                            required=False,
                            allow_blank=True,
                        ),
                    },
                ),
                responses={
                    200: OpenApiTypes.OBJECT,
                    **STANDARD_ERROR_RESPONSES,
                },
            )
        )(Decorated)
