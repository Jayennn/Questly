# Questly Admin

The operations console: identity review, moderation, the account directory, the
withdrawal queue and the audit log.
React + Vite, talking to the Django API in `../backend`.

## Running it

```bash
bun install
bun dev
```

Two processes, in this order:

```bash
# terminal 1 — the API
cd ../backend && direnv exec . .venv/bin/python manage.py runserver

# terminal 2 — the console
bun dev
```

`bun dev` serves on <http://127.0.0.1:5173> and proxies `/api` to
`http://127.0.0.1:8000`, so the client never needs an absolute URL and there is
no CORS preflight to configure. Point it somewhere else without editing a file:

```bash
VITE_API_ORIGIN=http://127.0.0.1:8012 bun dev
```

### Signing in

The console has no way to create an administrator, and should not. The first one
comes from shell access:

```bash
cd ../backend
direnv exec . .venv/bin/python manage.py seed_admin      # admin@questly.app
direnv exec . .venv/bin/python manage.py set_role <email> # later ones
```

A signed-in account without the `admin` role is refused at the login screen with
a sentence rather than a 403 on the first queue — the API refuses every admin
route regardless, so this check is for the operator, not for security.

## Screens

| Route | What it does | Endpoints |
|---|---|---|
| `/login` | Sign in; refuses a non-admin account | `POST /auth/login/` |
| `/` | Queue counts, API health, and the eight newest audit entries | `GET /health/`, one `page_size=1` read per queue, `GET /admin/audit-logs/` |
| `/verifications` | The review queue: claim a submission, read the identity number and the signed document, approve or reject | `GET /admin/verifications/`, `POST …/{id}/claim/`, `GET …/{id}/`, `POST …/{id}/approve/`, `POST …/{id}/reject/` |
| `/moderation` | Three views: report triage (forward or reject), reported quests (soft-delete with refund), reported accounts (suspend, ban, lift) | `GET /admin/reports/`, `GET …/{id}/`, `POST …/{id}/forward/`, `POST …/{id}/reject/`, `GET /admin/quests/reported/`, `GET/DELETE /admin/quests/{id}/`, `GET /admin/users/reported/`, `GET /admin/users/{id}/moderation/`, `POST …/suspend/`, `POST …/ban/`, `POST …/sanction/lift/` |
| `/users` | The account directory: search by username or email, filter by account and verification status, open any account and sanction it | `GET /admin/users/`, `GET /admin/users/{id}/moderation/`, `POST …/suspend/`, `POST …/ban/`, `POST …/sanction/lift/` |
| `/withdrawals` | The reconciliation queue: unresolved payouts with age, destination, ledger transaction, and the reconcile action | `GET /admin/withdrawals/`, `POST …/{id}/reconcile/` |
| `/audit-logs` | The append-only log: filter by action, target type, target id or actor id; each row expands to its recorded metadata | `GET /admin/audit-logs/` |

Every queue is a table; the decision it leads to opens in a sheet over it. The
listing stays mounted behind the panel on purpose — an operator deciding a row is
comparing it with the ones around it, and a full-page detail replaces that context
with one record.

The sidebar carries a count beside each queue. It is one query (`useAdminCounts`)
that asks every queue for a single row and reads the envelope's `count`, shared by
key with the dashboard, so the badge and the card cannot disagree. A failed count
hides the badge rather than blocking the page: the queue is still openable.

### The verification flow is ordered by the API, not by the screen

The queue deliberately carries no identity number. Reading one requires a claim
(`POST …/claim/`), which is an exclusive, expiring lease — so selecting a row
claims it first, and only then does the detail read answer with the NIK and a
presigned URL for the document. Every issuance is audited, the URL expires in
minutes, and nothing here stores or logs it.

### Moderation separates the report from the decision

Triage (forward, reject) lives on the report. Deleting a quest and sanctioning an
account live on the target, because that is the resource the audit trail names. A
suspension leaves quests and escrow untouched; a ban cancels and refunds them,
releases held assignments and closes pending applications; a lift restores access
without verifying the account. The screen says which is which rather than
presenting one "sanction" button.

### The reconcile action asks for its evidence

`POST …/{id}/reconcile/` is the one route in this console that moves money on an
operator's decision, so the form will not submit without the three facts that
justify it: the outcome (`succeeded` / `failed`), the provider reference the
decision was read from, and a reason of 10–500 characters. The reference and the
reason are stored on the row and written into the audit entry — a refund that
cannot be traced to a gateway dashboard is not reconcilable, it is a guess.

Only a `processing` row can be resolved. A settled or refunded one answers `409`,
because resolving it again is either a second refund or a settlement of money
already returned, and the screen shows the row as resolved rather than offering
the form.

`manage.py reconcile_withdrawals` still reads the gateway and is still the
routine path; this form is for the rows the gateway will not answer.

## Auth and session lifetime

- The access token is held in memory by `src/lib/api.ts` and mirrored into
  `sessionStorage`, so a reload keeps the operator signed in and closing the tab
  ends the session. Not `localStorage`: a token that can sanction, ban and read
  identity documents must not survive a tab close on a shared machine.
- A `401` from any request ends the session and returns to `/login`, so an expired
  token cannot leave a console rendering empty queues beside a stale name.
- Signing out revokes the refresh token server-side **and** clears the query
  cache, so the next operator on the same tab cannot see the previous one's data.
  A failed revocation is reported: the local session is gone either way, but the
  token stays valid until it expires.
- Unauthenticated visits to a guarded route redirect to `/login` and return to the
  path that was refused after signing in. Signed-in visits to `/login` redirect to
  the dashboard.

## Stack

| Piece | Why |
|---|---|
| React 19 + Vite | The template the design set specifies; Vite because a console is a build-time app, not a server-rendered one |
| Tailwind v4 | Theming lives in CSS (`src/index.css`), so there is no `tailwind.config.js` to drift |
| shadcn/ui (`radix-nova`) | Components are copied into `src/components/ui/`, so they are ours to change rather than a dependency to work around. `shadcn/tailwind.css` supplies the `data-open:` / `data-checked:` variants the current components are written against |
| next-themes | Light / dark / system, as a class on `<html>`; the palette is tokens in `src/index.css`, so a component never names a raw colour |
| Sonner | Toasts for the decisions that succeed — a sheet closing is otherwise the only feedback |
| TanStack Query | Server state: caching, refetch-on-focus, and a refusal rendered as a state instead of thrown into the tree |
| Axios | One instance with a base URL, a timeout, and interceptors — so the bearer token is attached and every failure is normalised in one place |
| React Router | A layout route holds the shell and a `RequireAuth` parent holds the gate, so navigation survives a page change |
| Zod + React Hook Form | A form's rules are declared once and both the input and the submit handler read them |

## Layout

```
src/
  app/            providers, query client, lazy route table, the auth gate,
                  the theme provider
  components/
    ui/           shadcn components (generated; edit freely)
    page.tsx      PageHeader, ErrorNotice, DataState, EmptyState, Pagination,
                  DetailSheet, DetailGrid/DetailRow, CopyId
    status-badge.tsx  status → colour, in one map
    boot.tsx      the first-paint fallback for a lazy route
    moderation/   the account panel, and the reported-accounts table
  lib/
    nav.ts        the sidebar / breadcrumb table
    theme.ts      the theme context and its types
    audit.ts      the audit action / target-type catalogue
    api.ts        the axios instance, interceptors, and `request()`
    auth.ts       sign-in, the non-admin check, sign-out revocation
    auth-provider.tsx  the session context
    session-storage.ts the tab-scoped token mirror
    queries.ts    every server-state hook and the `queryKeys` registry
    types.ts      the payload shapes the API returns
    format.ts     date, money and status formatters
    errors.ts     one sentence for a refusal
  routes/         one file per screen
```

## Conventions

- **A screen is named once.** `src/lib/nav.ts` holds the label, icon and route;
  the sidebar and the breadcrumb both read it. `src/app/router.tsx` is still the
  authority on what renders, and loads each screen on demand.
- **State has one colour map.** `StatusBadge` decides what `processing`,
  `banned` and `verified` look like; a screen that picked its own colour for a
  status is how two tables end up disagreeing about the same value.
- **The API is versioned in the path.** Every call goes through `request()` in
  `src/lib/api.ts`, which prepends `/api/v1` and the trailing slash. Call sites
  pass a version-relative path (`/users/me/`), so a v2 is one constant.
- **Branch on `error.code`, not `error.message`.** The backend's `message` is
  English prose for a log and may be reworded without the API version changing;
  `code` is the stable identifier. `ApiError` carries both, plus `details` keyed
  by field name.
- **Query keys go through `queryKeys`.** Invalidation matches by prefix, so a key
  written inline at a call site is a list that silently stops refreshing.
- **No hardcoded API URLs.** Every request goes through `src/lib/api.ts`, whose
  base is `VITE_API_URL` when set and the relative `/api/v1` otherwise. The dev
  proxy needs no variable; a cross-origin deployment sets it at build time.
- **Every failure is an `ApiError`.** `AxiosError`, timeouts and network faults
  are normalised by the response interceptor, so a screen handles one class:
  `status` (0 when nothing answered), `code`, `details`, `fieldError(field)`,
  `isUnauthenticated`, `isUnreachable`. A cancellation is re-thrown untouched, so
  TanStack Query still sees an abort rather than an error.

## Deploying to Vercel

`vercel.json` rewrites every path to `index.html`, so refreshing a nested route
(`/verifications`, `/moderation`, …) is handled by React Router rather than a
`404`. The API is on Railway, so the build needs its base URL:

| Vercel setting | Value |
|---|---|
| Root Directory | `admin` |
| Framework Preset | Vite |
| Build Command | `bun run build` |
| Output Directory | `dist` |
| Environment Variable | `VITE_API_URL=https://api-production-bfdcdb3a.up.railway.app/api/v1` |

Set `VITE_API_URL` for Production, Preview and Development (or leave it unset in
Development to keep the Vite proxy). The backend must allow the console's origin
through `CORS_ALLOWED_ORIGINS` / `CORS_ALLOWED_ORIGIN_REGEXES`; see
`deploy/README.md`.

## Checks

```bash
bun run build   # tsc -b && vite build
bun run lint    # oxlint
```

`bun run lint` reports one warning from `src/hooks/use-mobile.ts`, which is a
generated shadcn file: it sets state in an effect to track a media query. Left as
generated — it is the component library's, not this console's.
