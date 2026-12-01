"""The Admin's view of money out.

Two routes, and the difference between them is the whole design:

- `GET admin/withdrawals/` is the queue: which payouts are unresolved, how old
  they are, and which ledger transaction committed their funds. Read-only.
- `POST admin/withdrawals/{id}/reconcile/` is E-66: an operator resolves one
  payout, having read the gateway's dashboard. It moves money, so it requires
  evidence (a provider reference and a written reason), refuses a row whose funds
  have already moved, and writes an audit entry naming the operator.

The read is deliberately not rate limited — a queue an operator cannot page
through is a queue they cannot work. The write is, because a loop here is a loop
of refunds.
"""

import uuid
from typing import Any, cast

from rest_framework.decorators import api_view, permission_classes
from rest_framework.request import Request
from rest_framework.response import Response

from apps.users.permissions import IsAdmin
from apps.wallet import services
from apps.wallet.enums import WithdrawalStatus
from apps.wallet.selectors import list_withdrawals_for_admin
from apps.wallet.serializers import admin_withdrawal_payload
from config.errors import ServiceError
from config.responses import serviceErrorResponse, successResponse
from config.throttling import throttled


@api_view(["GET"])
@permission_classes([IsAdmin])
def withdrawals(request: Request) -> Response:
    """The reconciliation queue.

    Defaults to `processing`, the only non-terminal status this build has. That
    is a superset of the contract's `unknown`, not a synonym for it: `processing`
    covers reserved, submitted, and outcome-never-learned, and the schema does
    not record which of the three a row is in. `failure_code:
    "GATEWAY_UNCONFIRMED"` is the local signal that no payout id was learned.

    Not rate limited: this is an operator's tool, and a queue an operator cannot
    page through is a queue they cannot work.
    """
    try:
        page = list_withdrawals_for_admin(cast(dict[str, Any], request.query_params))
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    return successResponse(
        message="Withdrawals retrieved successfully",
        data={
            "count": page.count,
            "page": page.page,
            "page_size": page.page_size,
            "total_pages": page.total_pages,
            "results": [
                admin_withdrawal_payload(
                    row.withdrawal, ledger_transaction_id=row.ledger_transaction_id
                )
                for row in page.results
            ],
        },
    )


@api_view(["POST"])
@permission_classes([IsAdmin])
@throttled("withdrawal-reconcile", methods=("POST",))
def reconcile(request: Request, withdrawal_id: uuid.UUID) -> Response:
    """E-66: resolve a payout from the operator's evidence.

    The response is the row as it now stands, plus what moved. A client that had
    to re-read the queue to learn the new status would show the operator a stale
    row for one request, and a refund is not a change to leave ambiguous.
    """
    try:
        withdrawal = services.reconcile_withdrawal(
            request.user, withdrawal_id, cast(dict[str, Any], request.data)
        )
    except ServiceError as exc:
        return serviceErrorResponse(exc)

    refunded = withdrawal.status == WithdrawalStatus.FAILED
    return successResponse(
        message=(
            "Withdrawal reconciled as failed; the funds were returned"
            if refunded
            else "Withdrawal reconciled as succeeded"
        ),
        data={
            "withdrawal": admin_withdrawal_payload(
                withdrawal, ledger_transaction_id=None
            ),
            # The financial impact, stated once, so the client does not derive it
            # from the status and get the direction wrong.
            "refunded": (
                {
                    "amount": str(withdrawal.total_debited),
                    # Django provides `<fk>_id`; django-stubs does not declare it,
                    # hence the cast. Reaching through `withdrawal.user` instead
                    # would be a second query for an id already in hand.
                    "to_user_id": str(cast(Any, withdrawal).user_id),
                }
                if refunded
                else None
            ),
        },
    )
