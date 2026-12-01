import { useState } from "react";

import { AccountPanel } from "@/components/moderation/account-panel";
import { EmptyState, ErrorNotice, PageHeader, Pagination } from "@/components/page";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { formatDateTime, humanize } from "@/lib/format";
import { useUserDirectory, type DirectoryFilters } from "@/lib/queries";

/**
 * The account directory: find an account that nobody reported, and act on it.
 *
 * The queue under Moderation only reaches accounts with a live report, which is
 * the wrong door for the two cases an operator actually gets: a support message
 * about an account nobody complained about, and a decision taken outside a report
 * — a ban that follows a payment investigation, say.
 *
 * Read from `GET /admin/users/`, which is `IsAdmin` and returns the moderation
 * shape. The public `GET /users/` is untouched and still returns
 * `PublicProfileSerializer`: it carries no status, so a directory built on it could
 * filter by a field it could not show. That is the whole reason the admin listing
 * exists rather than a widened public one.
 *
 * The panel is the same component the reported-accounts queue opens, because it is
 * the same resource — the decision and its audit trail do not change with how the
 * account was found.
 */
export function UserDirectoryRoute() {
  const [draft, setDraft] = useState<DirectoryFilters>(NO_FILTERS);
  const [applied, setApplied] = useState<DirectoryFilters>(NO_FILTERS);
  const [selected, setSelected] = useState<string | null>(null);
  const directory = useUserDirectory(applied);

  const rows = directory.data?.results ?? [];

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Accounts"
        description="Every account, searchable by username or email. Sanctions are taken in the account panel, with the same trail as one reached from a report."
      />

      <form
        className="flex flex-wrap items-end gap-3 text-sm"
        onSubmit={(event) => {
          event.preventDefault();
          setApplied({ ...draft, page: 1 });
          setSelected(null);
        }}
      >
        <label className="flex flex-col gap-1">
          <span className="text-xs uppercase tracking-wide text-muted-foreground">
            Search
          </span>
          <Input
            className="w-72"
            placeholder="Username or email"
            value={draft.search}
            onChange={(event) =>
              setDraft((current) => ({ ...current, search: event.target.value }))
            }
          />
        </label>

        <label className="flex flex-col gap-1">
          <span className="text-xs uppercase tracking-wide text-muted-foreground">
            Account
          </span>
          <select
            className="h-8 rounded-lg border bg-transparent px-2 text-sm"
            value={draft.accountStatus}
            onChange={(event) =>
              setDraft((current) => ({
                ...current,
                accountStatus: event.target.value,
              }))
            }
          >
            {ACCOUNT_STATUSES.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>

        <label className="flex flex-col gap-1">
          <span className="text-xs uppercase tracking-wide text-muted-foreground">
            Verification
          </span>
          <select
            className="h-8 rounded-lg border bg-transparent px-2 text-sm"
            value={draft.verificationStatus}
            onChange={(event) =>
              setDraft((current) => ({
                ...current,
                verificationStatus: event.target.value,
              }))
            }
          >
            {VERIFICATION_STATUSES.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>

        <div className="flex items-center gap-2">
          <Button type="submit">Search</Button>
          <Button
            type="button"
            variant="outline"
            onClick={() => {
              setDraft(NO_FILTERS);
              setApplied(NO_FILTERS);
              setSelected(null);
            }}
            disabled={isBlank(draft) && isBlank(applied)}
          >
            Clear
          </Button>
        </div>
      </form>

      <ErrorNotice error={directory.error} />

      {directory.isPending ? (
        <EmptyState>Loading accounts…</EmptyState>
      ) : directory.isError ? null : rows.length === 0 ? (
        <EmptyState>No account matches these filters.</EmptyState>
      ) : (
        <div className="flex flex-col gap-2">
          {rows.map((row) => (
            <button
              key={row.id}
              type="button"
              onClick={() => setSelected(selected === row.id ? null : row.id)}
              className={`flex flex-col gap-1 rounded-lg border px-4 py-3 text-left text-sm transition-colors hover:bg-muted/50 ${
                selected === row.id ? "border-ring bg-muted/40" : ""
              }`}
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium">{row.username}</span>
                <Badge variant="outline">{humanize(row.account_status)}</Badge>
                <Badge variant="secondary">
                  {humanize(row.verification_status)}
                </Badge>
                <span className="text-xs text-muted-foreground">
                  Level {row.level} · Trust {row.trust_score}
                </span>
                <span className="ml-auto font-mono text-xs text-muted-foreground">
                  {row.id}
                </span>
              </div>
              <span className="text-xs text-muted-foreground">
                {row.email} · joined {formatDateTime(row.created_at)}
              </span>
            </button>
          ))}
        </div>
      )}

      {directory.data ? (
        <Pagination
          page={directory.data.page}
          totalPages={directory.data.total_pages}
          busy={directory.isFetching}
          onChange={(page) => {
            setApplied((current) => ({ ...current, page }));
            setSelected(null);
          }}
        />
      ) : null}

      {selected !== null ? <AccountPanel key={selected} id={selected} /> : null}
    </div>
  );
}

const NO_FILTERS: DirectoryFilters = {
  search: "",
  accountStatus: "",
  verificationStatus: "",
  page: 1,
};

/**
 * The two closed vocabularies the listing filters on — `AccountStatus` and
 * `VerificationStatus` in `apps/users/enums.py`. The endpoint refuses an unknown
 * value rather than filtering to nothing, so a stale entry here is a visible
 * refusal, not an empty page that reads as "no such account".
 */
const ACCOUNT_STATUSES = [
  { value: "", label: "Any status" },
  { value: "active", label: "Active" },
  { value: "suspended", label: "Suspended" },
  { value: "banned", label: "Banned" },
];

const VERIFICATION_STATUSES = [
  { value: "", label: "Any verification" },
  { value: "verified", label: "Verified" },
  { value: "pending_review", label: "Pending review" },
  { value: "unverified", label: "Unverified" },
  { value: "rejected", label: "Rejected" },
];

function isBlank(filters: DirectoryFilters): boolean {
  return (
    filters.search.trim() === "" &&
    filters.accountStatus === "" &&
    filters.verificationStatus === ""
  );
}
