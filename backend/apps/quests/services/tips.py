import uuid
from decimal import Decimal

from django.db import transaction

from apps.audit import services as audit
from apps.audit.models import AuditAction
from apps.notifications.enums import NotificationType
from apps.notifications.services import notify
from apps.quests.enums import QuestStatus
from apps.quests.models import Tip
from apps.users.models import User
from apps.wallet.enums import EntryDirection, EventType
from apps.wallet.services import ledger
from config.errors import ErrorCode, ServiceError

from .lifecycle import accepted_assignment, owned_locked


@transaction.atomic
def send_tip(
    giver: User, quest_id: uuid.UUID, *, key: str, amount: int, note: str = ""
) -> Tip:
    quest = owned_locked(giver, quest_id)
    if key.startswith("gw:") or not (
        8 <= len(key) <= 128 and key.isprintable() and key.strip()
    ):
        raise ServiceError(
            "A valid Idempotency-Key is required", code=ErrorCode.VALIDATION_ERROR
        )
    if quest.status not in (QuestStatus.COMPLETED, QuestStatus.PAID):
        raise ServiceError(
            "Complete the quest before tipping", 409, code=ErrorCode.QUEST_NOT_TIPPABLE
        )

    runner = accepted_assignment(quest).adventurer
    if giver.pk == runner.pk:
        raise ServiceError(
            "Cannot tip yourself", 409, code=ErrorCode.QUEST_NOT_TIPPABLE
        )

    if Tip.objects.filter(quest=quest).exclude(idempotency_key=key).exists():
        raise ServiceError("Tip already sent", 409, code=ErrorCode.TIP_ALREADY_SENT)
    tip, created = Tip.objects.get_or_create(
        giver=giver,
        idempotency_key=key,
        defaults={"quest": quest, "runner": runner, "amount": amount, "note": note},
    )
    if not created:
        if tip.pk != quest_id or tip.amount != amount or tip.note != note:
            raise ServiceError(
                "Key already used for another tip",
                409,
                code=ErrorCode.IDEMPOTENCY_KEY_REUSED,
            )
        return tip

    try:
        journal = ledger.post(
            event_type=EventType.TIP,
            idempotency_key=f"tip:quest:{quest_id}",
            reference_type="quest",
            reference_id=quest_id,
            entries=[
                ledger.Entry(
                    ledger.account_for(giver), EntryDirection.DEBIT, Decimal(amount)
                ),
                ledger.Entry(
                    ledger.account_for(runner), EntryDirection.CREDIT, Decimal(amount)
                ),
            ],
        )
    except ServiceError as exc:
        if exc.code == ErrorCode.INSUFFICIENT_BALANCE:
            raise ServiceError(exc.message, 400, code=exc.code) from exc
        raise

    audit.record(
        action=AuditAction.TIP_SENT,
        actor=giver,
        object_type="quest",
        object_id=quest_id,
        metadata={
            "ledger_transaction_id": str(journal.id),
            "amount": amount,
            "runner_id": str(runner.id),
        },
    )
    notify(
        recipient=runner,
        type=NotificationType.TIP_RECEIVED,
        payload={"quest_id": quest_id, "amount": amount, "note": note or None},
    )
    return tip
