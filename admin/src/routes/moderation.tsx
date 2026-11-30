import { useState } from "react";

import { PageHeader } from "@/components/page";
import { ReportsPanel } from "@/components/moderation/reports-panel";
import { QuestsPanel } from "@/components/moderation/quests-panel";
import { UsersPanel } from "@/components/moderation/users-panel";

/**
 * The moderation queue, in the three views the API serves.
 *
 * Reports, quests and accounts are separate endpoints because they are separate
 * decisions: triaging a complaint is not the same act as deleting the quest or
 * sanctioning the person. The tabs mirror that, rather than presenting one
 * merged feed the API does not have.
 */

const TABS = [
  { value: "reports", label: "Reports" },
  { value: "quests", label: "Reported quests" },
  { value: "users", label: "Reported accounts" },
] as const;

type Tab = (typeof TABS)[number]["value"];

export function ModerationRoute() {
  const [tab, setTab] = useState<Tab>("reports");

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Moderation"
        description="Reports are triaged here; the decision itself belongs to the target's own panel, because that is the resource the audit trail names."
      />

      <div className="flex flex-wrap items-center gap-2 text-sm">
        {TABS.map((entry) => (
          <button
            key={entry.value}
            type="button"
            onClick={() => setTab(entry.value)}
            className={`rounded-lg border px-2.5 py-1 transition-colors ${
              tab === entry.value
                ? "bg-muted text-foreground"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            {entry.label}
          </button>
        ))}
      </div>

      {tab === "reports" ? <ReportsPanel /> : null}
      {tab === "quests" ? <QuestsPanel /> : null}
      {tab === "users" ? <UsersPanel /> : null}
    </div>
  );
}
