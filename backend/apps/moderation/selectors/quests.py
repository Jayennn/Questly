"""The quests an Admin has to look at: the queue, grouped by quest."""

from collections.abc import Mapping
from typing import Any

from apps.moderation.models import ReportTargetType
from apps.moderation.selectors.reports import report_rows, sorted_reported
from apps.quests.models import Quest


def list_reported_quests(params: Mapping[str, Any]) -> dict[str, Any]:
    """E-54: the moderation queue, grouped by quest."""
    ids, page, page_size, total = sorted_reported(
        ReportTargetType.QUEST,
        params,
        eligible=Quest.objects.values_list("id", flat=True),
    )

    quests = Quest.objects.select_related("quest_giver").in_bulk(ids)
    reports = report_rows(ReportTargetType.QUEST, ids)

    results = []
    for quest_id in ids:
        quest = quests.get(quest_id)
        if quest is None:
            continue
        entry = reports[quest_id]
        latest = entry["latest"]
        results.append(
            {
                "quest": {
                    "id": str(quest.id),
                    "title": quest.title,
                    "status": quest.status,
                    "payment_amount": quest.payment_amount,
                    "created_at": quest.created_at.isoformat(),
                },
                "report_count": entry["count"],
                "latest_report": (
                    {
                        "id": str(latest.id),
                        "category": latest.category,
                        "created_at": latest.created_at.isoformat(),
                    }
                    if latest is not None
                    else None
                ),
                "quest_giver": {
                    "id": str(quest.quest_giver.id),
                    "username": quest.quest_giver.username,
                    "account_status": quest.quest_giver.account_status,
                },
            }
        )

    return {
        "count": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size,
        "results": results,
    }
