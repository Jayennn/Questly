"""The Admin's view of money out.

Read-only. Settling or reversing an unknown payout is a money movement with an
evidence requirement, and the contract makes it a `POST` that posts to the
ledger; this module deliberately contains no such route. The operator-facing
half that *is* safe — seeing which payouts are unresolved, how old they are, and
which ledger transaction committed their funds — is here.
"""

from typing import Any, cast

from rest_framework.decorators import api_view, permission_classes
from rest_framework.request import Request
from rest_framework.response import Response

from apps.users.permissions import IsAdmin
from apps.wallet.selectors import list_withdrawals_for_admin
from apps.wallet.serializers import admin_withdrawal_payload
from config.errors import ServiceError
from config.responses import serviceErrorResponse, successResponse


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
