import { Link } from "react-router";

import { PageHeader } from "@/components/page";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useAuth } from "@/lib/auth";
import { describeError } from "@/lib/errors";
import { useHealth } from "@/lib/queries";

/**
 * Dashboard.
 *
 * A health probe and the screens, because that is what an operator needs on
 * arrival: whether the API is answering, and the shortest path to the work. The
 * counts are not fetched here — each screen loads its own first page, and a
 * dashboard that fired five listings would be five queries to render numbers
 * nobody acts on.
 */
export function DashboardRoute() {
  const health = useHealth();
  const { user } = useAuth();

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Dashboard"
        description={`Signed in as ${user?.username ?? "—"}. Decisions taken here are audited.`}
      />

      <Card className="max-w-md">
        <CardHeader>
          <CardTitle>API</CardTitle>
          <CardDescription>
            <code className="text-xs">GET /api/v1/health/</code>, through the dev
            proxy.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex items-center gap-2 text-sm">
          {health.isPending && <Badge variant="outline">Checking…</Badge>}

          {health.isSuccess && (
            <>
              <Badge variant="secondary">Reachable</Badge>
              <span className="text-muted-foreground">{health.data.status}</span>
            </>
          )}

          {health.isError && (
            <>
              <Badge variant="destructive">Unreachable</Badge>
              <span className="text-muted-foreground">
                {describeError(health.error)}
              </span>
            </>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <QueueCard
          to="/verifications"
          title="Verification queue"
          description="Claim a submission, compare the legal name against the identity document, then approve or reject."
        />
        <QueueCard
          to="/moderation"
          title="Moderation"
          description="Triage reports, then delete a violating quest or sanction an account."
        />
        <QueueCard
          to="/users"
          title="Accounts"
          description="Find an account nobody reported, then suspend, ban or lift a sanction on it."
        />
        <QueueCard
          to="/withdrawals"
          title="Withdrawals"
          description="Payouts the gateway has not resolved, with the age and ledger transaction of each."
        />
        <QueueCard
          to="/audit-logs"
          title="Audit log"
          description="Every decision already taken, filterable by action, target and actor."
        />
      </div>
    </div>
  );
}

function QueueCard({
  to,
  title,
  description,
}: {
  to: string;
  title: string;
  description: string;
}) {
  return (
    <Link to={to} className="block">
      <Card className="h-full transition-colors hover:bg-muted/40">
        <CardHeader>
          <CardTitle>{title}</CardTitle>
          <CardDescription>{description}</CardDescription>
        </CardHeader>
      </Card>
    </Link>
  );
}
