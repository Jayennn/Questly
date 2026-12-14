import { useState } from "react";
import { SearchIcon, XIcon } from "lucide-react";

import {
  CopyId,
  DataState,
  PageHeader,
  Pagination,
} from "@/components/page";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ChevronDownIcon } from "lucide-react";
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
import { actionLabel, AUDIT_ACTIONS, OBJECT_TYPES, objectTypeLabel } from "@/lib/audit";
import { fieldError } from "@/lib/errors";
import { formatDateTime, humanize } from "@/lib/format";
import { useAuditLogs, type AuditLogFilters } from "@/lib/queries";
import type { AuditLogRow } from "@/lib/types";

/**
 * The audit log: every decision an Admin — or the system acting for one — wrote.
 *
 * Read-only, and there is no screen that edits an entry: the log is append-only in
 * the backend, so a console that offered an edit would be offering something the
 * API refuses. The filters are the endpoint's own — actor, action, object type and
 * object id — because a filter the reader invents is a query that answers a
 * question the log does not record.
 *
 * The action and target-type catalogues live in `lib/audit.ts`, because the
 * dashboard prints the same words for the same rows.
 */
const NO_FILTERS: AuditLogFilters = {
  action: "",
  objectType: "",
  objectId: "",
  actorId: "",
  page: 1,
};

/** Whether a set of filters narrows anything — the page number alone does not. */
function isBlank(filters: AuditLogFilters): boolean {
  return (
    filters.action === "" &&
    filters.objectType === "" &&
    filters.objectId.trim() === "" &&
    filters.actorId.trim() === ""
  );
}

export function AuditLogRoute() {
  // Two states on purpose: the form holds what the operator is typing, the query
  // holds what was submitted. One state would re-query the log on every keystroke
  // of a UUID, which is both a request per character and a list that changes under
  // the cursor.
  const [draft, setDraft] = useState<AuditLogFilters>(NO_FILTERS);
  const [applied, setApplied] = useState<AuditLogFilters>(NO_FILTERS);
  const log = useAuditLogs(applied);

  const rows = log.data?.results ?? [];

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Audit log"
        description="Append-only: every entry was written by the endpoint that took the decision. Newest first, and the filters are the ones the log can actually answer."
      />

      <form
        className="flex flex-wrap items-center gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          setApplied({ ...draft, page: 1 });
        }}
      >
        <Select
          value={draft.action === "" ? "any" : draft.action}
          onValueChange={(value) =>
            setDraft((current) => ({
              ...current,
              action: value === "any" ? "" : value,
            }))
          }
        >
          <SelectTrigger size="sm" className="w-52">
            <SelectValue placeholder="Action" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="any">Any action</SelectItem>
            {AUDIT_ACTIONS.map((option) => (
              <SelectItem key={option.value} value={option.value}>
                {option.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>

        <Select
          value={draft.objectType === "" ? "any" : draft.objectType}
          onValueChange={(value) =>
            setDraft((current) => ({
              ...current,
              objectType: value === "any" ? "" : value,
            }))
          }
        >
          <SelectTrigger size="sm" className="w-48">
            <SelectValue placeholder="Target type" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="any">Any target</SelectItem>
            {OBJECT_TYPES.map((option) => (
              <SelectItem key={option.value} value={option.value}>
                {option.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>

        <InputGroup className="w-full sm:w-56">
          <InputGroupAddon>
            <SearchIcon />
          </InputGroupAddon>
          <InputGroupInput
            className="font-mono"
            placeholder="Target id"
            value={draft.objectId}
            onChange={(event) =>
              setDraft((current) => ({
                ...current,
                objectId: event.target.value,
              }))
            }
            aria-invalid={Boolean(fieldError(log.error, "object_id"))}
          />
        </InputGroup>

        <InputGroup className="w-full sm:w-56">
          <InputGroupAddon>
            <SearchIcon />
          </InputGroupAddon>
          <InputGroupInput
            className="font-mono"
            placeholder="Actor id"
            value={draft.actorId}
            onChange={(event) =>
              setDraft((current) => ({
                ...current,
                actorId: event.target.value,
              }))
            }
            aria-invalid={Boolean(fieldError(log.error, "actor_id"))}
          />
        </InputGroup>

        <Button type="submit" size="sm">
          Apply
        </Button>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => {
            setDraft(NO_FILTERS);
            setApplied(NO_FILTERS);
          }}
          disabled={isBlank(draft) && isBlank(applied)}
        >
          <XIcon />
          Clear
        </Button>

        {log.isFetching && !log.isPending ? (
          <Spinner className="text-muted-foreground" />
        ) : null}
      </form>

      <DataState
        isPending={log.isPending}
        isError={log.isError}
        error={log.error}
        isEmpty={rows.length === 0}
        loading="the log"
        empty="No entries match these filters."
      >
        <div className="overflow-hidden rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-44">When</TableHead>
                <TableHead className="w-52">Actor</TableHead>
                <TableHead>Action</TableHead>
                <TableHead className="hidden md:table-cell">Target</TableHead>
                <TableHead className="w-10" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((row) => (
                <LogRow key={row.id} row={row} />
              ))}
            </TableBody>
          </Table>
        </div>
      </DataState>

      {log.data ? (
        <Pagination
          page={log.data.page}
          totalPages={log.data.total_pages}
          busy={log.isFetching}
          onChange={(page) => setApplied((current) => ({ ...current, page }))}
        />
      ) : null}
    </div>
  );
}

function LogRow({ row }: { row: AuditLogRow }) {
  /**
   * Expanded here rather than through `Collapsible`.
   *
   * A collapsible cannot wrap two table rows: `asChild` needs one element, and
   * a fragment is not one — React refuses the `data-state` prop it forwards.
   * The detail is a sibling row, so the row owns the boolean and renders the
   * second row itself.
   */
  const [expanded, setExpanded] = useState(false);
  const hasMetadata = Object.keys(row.metadata).length > 0;

  return (
    <>
      <TableRow>
        <TableCell className="whitespace-nowrap text-muted-foreground">
          {formatDateTime(row.created_at)}
        </TableCell>
        <TableCell>
          <div className="flex min-w-0 flex-col">
            <span className="truncate" title={row.actor.username}>
              {row.actor.username}
            </span>
            {/*
              A null id is an entry no human wrote — a sweep or a gateway
              callback — and the username is the label the writer recorded for
              itself. Saying so keeps "system" from reading like an account
              named system.
            */}
            {row.actor.id === null ? (
              <span className="text-xs text-muted-foreground">
                no human actor
              </span>
            ) : (
              <CopyId value={row.actor.id} />
            )}
          </div>
        </TableCell>
        <TableCell>
          <Badge variant="outline">{actionLabel(row.action)}</Badge>
        </TableCell>
        <TableCell className="hidden md:table-cell">
          <div className="flex min-w-0 flex-col gap-0.5">
            <span className="text-xs text-muted-foreground">
              {objectTypeLabel(row.object_type)}
            </span>
            <CopyId value={row.object_id} />
          </div>
        </TableCell>
        <TableCell className="text-right">
          {hasMetadata ? (
            <Button
              variant="ghost"
              size="icon-sm"
              aria-expanded={expanded}
              aria-label={expanded ? "Hide recorded detail" : "Show recorded detail"}
              onClick={() => setExpanded((current) => !current)}
            >
              <ChevronDownIcon
                className={expanded ? "rotate-180 transition-transform" : "transition-transform"}
              />
            </Button>
          ) : null}
        </TableCell>
      </TableRow>
      {expanded && hasMetadata ? (
        <TableRow className="bg-muted/40 hover:bg-muted/40">
          <TableCell colSpan={5}>
            <Metadata value={row.metadata} />
          </TableCell>
        </TableRow>
      ) : null}
    </>
  );
}

/**
 * The entry's recorded detail, as key/value pairs.
 *
 * Rendered generically rather than per action: the backend writes a different
 * metadata shape for each event, and a screen that knew them all would need a
 * branch per writer — the next writer would then be invisible here. Values that
 * are not scalars are shown as JSON, which is what they are.
 */
function Metadata({ value }: { value: Record<string, unknown> }) {
  return (
    <dl className="grid grid-cols-1 gap-x-6 gap-y-1 py-1 text-xs sm:grid-cols-2 lg:grid-cols-3">
      {Object.entries(value).map(([key, entry]) => (
        <div key={key} className="flex min-w-0 gap-2">
          <dt className="shrink-0 text-muted-foreground">{humanize(key)}</dt>
          <dd className="min-w-0 break-all font-mono">
            {entry === null || entry === undefined
              ? "—"
              : typeof entry === "string"
                ? entry
                : typeof entry === "number" || typeof entry === "boolean"
                  ? String(entry)
                  : JSON.stringify(entry)}
          </dd>
        </div>
      ))}
    </dl>
  );
}
