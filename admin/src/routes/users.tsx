import { useState } from "react";
import { SearchIcon } from "lucide-react";

import { AccountPanel } from "@/components/moderation/account-panel";
import {
  CopyId,
  DataState,
  DetailSheet,
  PageHeader,
  Pagination,
} from "@/components/page";
import { StatusBadge } from "@/components/status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  InputGroup,
  InputGroupAddon,
  InputGroupInput,
} from "@/components/ui/input-group";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Spinner } from "@/components/ui/spinner";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { formatDateTime } from "@/lib/format";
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
 * `PublicProfileSerializer`: it carries no status, so a directory built on it
 * could filter by a field it could not show.
 *
 * The search is a form, not a live query: the endpoint matches on a substring of
 * username or email, and a request per keystroke would be a request per character
 * of an email address. The panel is the same component the reported-accounts
 * queue opens, because it is the same resource.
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
        className="flex flex-wrap items-center gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          setApplied({ ...draft, page: 1 });
          setSelected(null);
        }}
      >
        <InputGroup className="w-full sm:w-80">
          <InputGroupAddon>
            <SearchIcon />
          </InputGroupAddon>
          <InputGroupInput
            placeholder="Username or email"
            value={draft.search}
            onChange={(event) =>
              setDraft((current) => ({ ...current, search: event.target.value }))
            }
          />
        </InputGroup>

        <Select
          value={draft.accountStatus === "" ? "any" : draft.accountStatus}
          onValueChange={(value) =>
            setDraft((current) => ({
              ...current,
              accountStatus: value === "any" ? "" : value,
            }))
          }
        >
          <SelectTrigger size="sm" className="w-40">
            <SelectValue placeholder="Account" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="any">Any status</SelectItem>
            {ACCOUNT_STATUSES.map((option) => (
              <SelectItem key={option.value} value={option.value}>
                {option.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>

        <Select
          value={
            draft.verificationStatus === "" ? "any" : draft.verificationStatus
          }
          onValueChange={(value) =>
            setDraft((current) => ({
              ...current,
              verificationStatus: value === "any" ? "" : value,
            }))
          }
        >
          <SelectTrigger size="sm" className="w-44">
            <SelectValue placeholder="Verification" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="any">Any verification</SelectItem>
            {VERIFICATION_STATUSES.map((option) => (
              <SelectItem key={option.value} value={option.value}>
                {option.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>

        {/*
         * Always enabled. A search that is only enabled once the box differs from
         * the last search reads as broken on first load — the operator has typed
         * nothing yet and the control already looks unavailable.
         */}
        <Button type="submit" size="sm">
          Search
        </Button>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => {
            setDraft(NO_FILTERS);
            setApplied(NO_FILTERS);
            setSelected(null);
          }}
          disabled={isBlank(draft) && isBlank(applied)}
        >
          Clear
        </Button>

        {directory.isFetching && !directory.isPending ? (
          <Spinner className="text-muted-foreground" />
        ) : null}
      </form>

      <DataState
        isPending={directory.isPending}
        isError={directory.isError}
        error={directory.error}
        isEmpty={rows.length === 0}
        loading="accounts"
        empty="No account matches these filters."
      >
        <div className="overflow-hidden rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Account</TableHead>
                <TableHead className="hidden lg:table-cell">Email</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="hidden md:table-cell">
                  Verification
                </TableHead>
                <TableHead className="text-right">Level</TableHead>
                <TableHead className="text-right">Trust</TableHead>
                <TableHead className="hidden lg:table-cell">Joined</TableHead>
                <TableHead className="w-24 text-right">Action</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((row) => (
                <TableRow key={row.id}>
                  <TableCell>
                    <div className="flex min-w-0 flex-col">
                      <span className="flex items-center gap-1.5">
                        <span className="truncate font-medium">
                          {row.username}
                        </span>
                        {row.is_superuser || row.is_staff || row.role === "admin" ? (
                          <Badge variant="default">
                            {row.is_superuser ? "Superuser" : "Admin"}
                          </Badge>
                        ) : null}
                      </span>
                      <CopyId value={row.id} />
                    </div>
                  </TableCell>
                  <TableCell className="hidden max-w-64 truncate text-muted-foreground lg:table-cell">
                    {row.email}
                  </TableCell>
                  <TableCell>
                    <StatusBadge value={row.account_status} />
                  </TableCell>
                  <TableCell className="hidden md:table-cell">
                    <StatusBadge value={row.verification_status} />
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {row.level}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {row.trust_score}
                  </TableCell>
                  <TableCell className="hidden text-muted-foreground lg:table-cell">
                    {formatDateTime(row.created_at)}
                  </TableCell>
                  <TableCell className="text-right">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setSelected(row.id)}
                    >
                      Open
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </DataState>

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

      <DetailSheet
        open={selected !== null}
        onOpenChange={(open) => {
          if (!open) {
            setSelected(null);
          }
        }}
        title="Account"
        description="Suspend, ban or lift. Each is a separate decision with its own consequence."
      >
        {selected !== null ? <AccountPanel key={selected} id={selected} /> : null}
      </DetailSheet>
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
  { value: "active", label: "Active" },
  { value: "suspended", label: "Suspended" },
  { value: "banned", label: "Banned" },
];

const VERIFICATION_STATUSES = [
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
