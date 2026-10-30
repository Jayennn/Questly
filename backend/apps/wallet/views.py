"""Wallet, top-up, withdrawal, and payment webhook endpoints.

Exposes user wallet reads and mutations behind the centralized account and
verification gate, alongside the provider-authenticated webhook endpoints that
verify raw body signatures before parsing.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict
from typing import Any, cast

from django.conf import settings
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.exceptions import ApiError
from apps.accounts.idempotency import IDEMPOTENCY_HEADER, idempotent
from apps.accounts.models import User
from apps.accounts.permissions import Capability, Principal
from apps.wallet import reconciliation
from apps.wallet.models import (
    AccountType,
    Direction,
    EventType,
    LedgerAccount,
    LedgerEntry,
    PaymentTransaction,
    Withdrawal,
    WithdrawalStatus,
)
from apps.wallet.providers.base import (
    CallbackCredentials,
    PaymentProvider,
    PayoutEvent,
    SignatureError,
    TopUpEvent,
)
from apps.wallet.providers.xendit import XenditProvider
from apps.wallet.serializers import (
    TopUpRequestSerializer,
    WithdrawalRequestSerializer,
)
from apps.wallet.services import (
    clearing_balance_for,
    detailed_wallet_summary,
    request_top_up,
    serialize_ledger_entry,
    serialize_payment,
    serialize_withdrawal,
    submit_withdrawal,
    wallet_summary,
)
from apps.wallet.webhooks import WebhookResponse, handle_payout, handle_top_up
from apps.wallet.withdrawals import Destination
from config.pagination import CursorPagination, PageNumberPagination
from config.query_params import (
    invalid_param,
    parse_sort_param,
    parse_window,
    split_enum_param,
)


def default_provider() -> PaymentProvider:
    """Return the configured payment provider adapter.

    Kept as a single factory function so tests can swap the provider without
    patching a module-level instance.
    """
    return XenditProvider()


def _invalid(code: str) -> Response:
    """Return a 400 error response with a bare error code for webhook rejections."""
    return Response({"error": {"code": code}}, status=400)


# --- user wallet, ledger, top-up, and withdrawal views -----------------------


class WalletDetailView(APIView):
    """Return the caller's derived wallet balances, ledger ranges, and held breakdown."""

    capability = Capability.READ

    def get(self, request: Request) -> Response:
        """Compute and return the authenticated caller's wallet summary."""
        user = cast(User, request.user)
        return Response(detailed_wallet_summary(user))


class WalletTransactionsView(APIView):
    """List the caller's ledger entries newest-first with cursor pagination."""

    capability = Capability.READ

    def get(self, request: Request) -> Response:
        """Filter, paginate, and serialise the caller's ledger entries."""
        user = cast(User, request.user)
        queryset = (
            LedgerEntry.objects.filter(
                account__user=user,
                account__account_type__in=(
                    AccountType.USER_AVAILABLE,
                    AccountType.USER_ESCROW,
                ),
            )
            .select_related("account", "transaction")
            .order_by("-seq")
        )

        account_code = request.query_params.get("account_code")
        if account_code is not None:
            owned = LedgerAccount.objects.filter(code=account_code, user=user).first()
            if owned is None:
                raise ApiError(
                    "FORBIDDEN_RESOURCE",
                    "The requested ledger account does not belong to this caller.",
                )
            queryset = queryset.filter(account=owned)

        event_types = split_enum_param(request, "event_type", set(EventType.values))
        if event_types:
            queryset = queryset.filter(transaction__event_type__in=event_types)

        direction = request.query_params.get("direction")
        if direction is not None:
            if direction not in set(Direction.values):
                raise invalid_param("direction", "must be 'debit' or 'credit'")
            queryset = queryset.filter(direction=direction)

        quest_id_raw = request.query_params.get("quest_id")
        if quest_id_raw is not None:
            try:
                quest_uuid = uuid.UUID(quest_id_raw)
            except ValueError as exc:
                raise invalid_param("quest_id", "must be a valid UUID") from exc
            queryset = queryset.filter(
                transaction__reference_type="quest",
                transaction__reference_id=quest_uuid,
            )

        created_from, created_to = parse_window(request, "created_from", "created_to")
        if created_from is not None:
            queryset = queryset.filter(created_at__gte=created_from)
        if created_to is not None:
            queryset = queryset.filter(created_at__lte=created_to)

        paginator = CursorPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        data = [serialize_ledger_entry(entry) for entry in page]
        return paginator.get_paginated_response(data)


class TopUpCreateView(APIView):
    """Create a pending top-up payment instruction without mutating the ledger."""

    capability = Capability.MONEY

    def provider(self) -> PaymentProvider:
        """Return the payment provider adapter used to generate instructions."""
        return default_provider()

    @idempotent("wallet.topup", resource_scoped=False)
    def post(self, request: Request) -> Response:
        """Validate the request and issue a pending payment instruction."""
        serializer = TopUpRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = cast(User, request.user)
        top_up = request_top_up(
            user=user,
            amount=serializer.validated_data["amount"],
            payment_method=serializer.validated_data["payment_method"],
            provider=self.provider(),
        )
        return Response(
            {
                "payment": serialize_payment(top_up.payment, include_polling_fields=False),
                "payment_instructions": top_up.instructions,
            },
            status=status.HTTP_201_CREATED,
        )


class TopUpDetailView(APIView):
    """Return the current settlement state of a single top-up payment to its owner."""

    capability = Capability.READ

    def get(self, request: Request, payment_id: str) -> Response:
        """Look up the caller's top-up payment or return 404 when absent or foreign."""
        try:
            parsed_id = uuid.UUID(payment_id)
        except ValueError as exc:
            raise ApiError("RESOURCE_NOT_FOUND", "The requested resource does not exist.") from exc

        user = cast(User, request.user)
        payment = (
            PaymentTransaction.objects.filter(id=parsed_id, wallet__user=user)
            .select_related("wallet__user")
            .first()
        )
        if payment is None:
            raise ApiError("RESOURCE_NOT_FOUND", "The requested resource does not exist.")
        return Response(serialize_payment(payment, include_polling_fields=True))


class WithdrawCreateView(APIView):
    """Reserve funds for a bank payout and record the withdrawal request."""

    capability = Capability.MONEY

    @idempotent("wallet.withdraw", resource_scoped=False)
    def post(self, request: Request) -> Response:
        """Validate the destination, reserve the funds, and ask the gateway to pay out.

        The answer decides the reported state: the gateway took it, refused it, or
        did not answer. A refusal has already returned the money by the time this
        returns, and a silent gateway has left it in clearing rather than guessing.
        """
        serializer = WithdrawalRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = cast(User, request.user)
        data = serializer.validated_data
        destination = Destination(
            bank_code=data["bank_code"],
            account_number=data["account_number"],
            account_holder_name=data["account_holder_name"],
        )
        client_key = str(request.headers.get(IDEMPOTENCY_HEADER, ""))
        withdrawal = submit_withdrawal(
            user=user,
            amount=data["amount"],
            destination=destination,
            idempotency_key=client_key,
            provider=default_provider(),
        )
        summary = wallet_summary(user)
        return Response(
            {
                "withdrawal": serialize_withdrawal(withdrawal, include_detail_fields=False),
                "wallet": {
                    "available_balance": summary.available_balance,
                    "held_balance": summary.held_balance,
                    "clearing_balance": clearing_balance_for(user),
                    "ledger_range": asdict(summary.ledger_range),
                },
            },
            status=status.HTTP_202_ACCEPTED,
        )


class WithdrawalListView(APIView):
    """List the caller's withdrawals newest-first with cursor pagination."""

    capability = Capability.READ

    def get(self, request: Request) -> Response:
        """Filter, paginate, and serialise the caller's withdrawal history."""
        user = cast(User, request.user)
        queryset = Withdrawal.objects.filter(wallet__user=user).order_by("-requested_at", "id")
        statuses = split_enum_param(request, "status", set(WithdrawalStatus.values))
        if statuses:
            queryset = queryset.filter(status__in=statuses)

        paginator = CursorPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        data = [serialize_withdrawal(row, include_detail_fields=True) for row in page]
        return paginator.get_paginated_response(data)


# --- provider-authenticated webhook views ------------------------------------


class SignedWebhookView[EventT: (TopUpEvent, PayoutEvent)](APIView):
    """Shared verification base view so both webhook endpoints authenticate identically.

    A subclass supplies `normalise` (the adapter method that turns a verified body
    into a normalised event) and `apply` (the handler). Everything else — verify,
    parse, answer — is the same for both, which is why it is written once.
    """

    authentication_classes: list[Any] = []
    permission_classes: list[Any] = []

    def provider(self) -> PaymentProvider:
        """Return the payment provider adapter used to verify and parse callbacks."""
        return default_provider()

    def normalise(self, provider: PaymentProvider, payload: dict[str, object]) -> EventT:
        """Parse and normalise the verified webhook payload into a domain event."""
        raise NotImplementedError

    def apply(self, event: EventT) -> WebhookResponse:
        """Apply the normalised webhook event and return the handler response."""
        raise NotImplementedError

    def post(self, request: Request) -> Response:
        """Verify, then parse, then apply.

        One `try` with two clauses because the two failures have different causes
        and different answers: a body that does not prove its origin is
        `INVALID_SIGNATURE`, while a body that does but is malformed is a provider
        bug and is `VALIDATION_ERROR`. Leaving the parse outside the guard turned a
        JSON array posted with a valid signature into a `500`.
        """
        provider = self.provider()
        try:
            # `request.body` is the bytes the provider signed. `request.data` is
            # already parsed and cannot be re-serialised byte-identically, which is
            # why verification happens on the former.
            provider.verify(
                raw_body=request.body,
                credentials=CallbackCredentials(
                    signature=request.headers.get("X-Callback-Signature", ""),
                    timestamp=request.headers.get("X-Callback-Timestamp", ""),
                    callback_token=request.headers.get("X-Callback-Token", ""),
                ),
            )
            payload = request.data
            if not isinstance(payload, dict):
                raise ValueError("The callback body must be a JSON object.")
            event = self.normalise(provider, payload)
        except SignatureError:
            return _invalid("INVALID_SIGNATURE")
        except ValueError:
            return _invalid("VALIDATION_ERROR")

        result = self.apply(event)
        return Response(result.body, status=result.status_code)


class TopUpWebhookView(SignedWebhookView[TopUpEvent]):
    """Handle `POST /api/payments/webhook` callbacks for top-up events."""

    def normalise(self, provider: PaymentProvider, payload: dict[str, object]) -> TopUpEvent:
        """Normalise a verified top-up callback payload."""
        return provider.parse_top_up(payload)

    def apply(self, event: TopUpEvent) -> WebhookResponse:
        """Apply a normalised top-up event to the payment and ledger."""
        return handle_top_up(event)


class PayoutWebhookView(SignedWebhookView[PayoutEvent]):
    """Handle `POST /api/payments/payout-webhook` callbacks for payout events."""

    def normalise(self, provider: PaymentProvider, payload: dict[str, object]) -> PayoutEvent:
        """Normalise a verified payout callback payload."""
        return provider.parse_payout(payload)

    def apply(self, event: PayoutEvent) -> WebhookResponse:
        """Apply a normalised payout event to the withdrawal and ledger."""
        return handle_payout(event)


# --- operator views for money the platform could not decide -------------------


class AdminWithdrawalQueueView(APIView):
    """List withdrawals an operator has to decide about, with their age and window.

    The default is what actually needs a person: the state nothing automatic can
    resolve, plus a submission that has waited past its reconciliation window
    because nothing escalated it. Every other state is a filter asked for by name.
    """

    principal = Principal.ADMIN
    capability = Capability.READ

    def get(self, request: Request) -> Response:
        """Return one page of the withdrawal queue."""
        statuses = split_enum_param(request, "status", set(WithdrawalStatus.values))
        bank_code = request.query_params.get("bank_code") or None
        if bank_code is not None and bank_code not in settings.GATEWAY_BANK_CODES:
            raise invalid_param("bank_code", "not a configured bank code")
        requested_from, requested_to = parse_window(request, "requested_from", "requested_to")
        sort = parse_sort_param(request, "sort", {"requested_at", "-requested_at"}, "requested_at")
        rows = reconciliation.queue(
            statuses=statuses or None,
            bank_code=bank_code,
            requested_from=requested_from,
            requested_to=requested_to,
            sort=sort,
        )
        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(rows, request, view=self)
        return paginator.get_paginated_response([reconciliation.serialize_row(row) for row in page])


class AdminWithdrawalReconcileView(APIView):
    """Resolve one unknown withdrawal from the evidence an operator names.

    This is the only path that can return money from `unknown`, which is why it
    demands evidence for a terminal decision and refuses another inconclusive
    attempt once the window has closed.
    """

    principal = Principal.ADMIN
    capability = Capability.WRITE

    def post(self, request: Request, withdrawal_id: uuid.UUID) -> Response:
        """Record one reconciliation decision and report the withdrawal it decided."""
        outcome = str(request.data.get("outcome") or "")
        if outcome not in reconciliation.OUTCOMES:
            raise invalid_param("outcome", "not a reconciliation outcome")
        note = str(request.data.get("note") or "").strip()
        if not 10 <= len(note) <= 500:
            raise invalid_param("note", "must be 10 to 500 characters")
        evidence = str(request.data.get("provider_evidence_reference") or "").strip()
        if outcome in reconciliation.TERMINAL_OUTCOMES and not evidence:
            raise invalid_param(
                "provider_evidence_reference",
                "required for a terminal decision",
            )

        payload = reconciliation.reconcile(
            admin=cast(User, request.user),
            withdrawal_id=withdrawal_id,
            outcome=outcome,
            evidence=evidence,
            note=note,
        )
        return Response(payload)
