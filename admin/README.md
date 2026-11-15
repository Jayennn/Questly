# Questly Admin

The operations console: verification review, sanctions, reports, moderation and
the audit log. React + Vite, talking to the Django API in `../backend`.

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

## Stack

| Piece | Why |
|---|---|
| React 19 + Vite | The template the design set specifies; Vite because a console is a build-time app, not a server-rendered one |
| Tailwind v4 | Theming lives in CSS (`src/index.css`), so there is no `tailwind.config.js` to drift |
| shadcn/ui | Components are copied into `src/components/ui/`, so they are ours to change rather than a dependency to work around |
| TanStack Query | Server state: caching, refetch-on-focus, and a refusal rendered as a state instead of thrown into the tree |
| Axios | One instance with a base URL, a timeout, and interceptors — so the bearer token is attached and every failure is normalised in one place |
| React Router | A layout route holds the shell, so navigation survives a page change |
| Zod + React Hook Form | A form's rules are declared once and both the input and the submit handler read them |

## Layout

```
src/
  app/          providers, query client, route table
  components/
    ui/         shadcn components (generated; edit freely)
  lib/
    api.ts      the axios instance, interceptors, and `request()`
  routes/       one file per screen
```

## Conventions

- **The API is versioned in the path.** Every call goes through `request()` in
  `src/lib/api.ts`, which prepends `/api/v1` and the trailing slash. Call sites
  pass a version-relative path (`/users/me/`), so a v2 is one constant.
- **Branch on `error.code`, not `error.message`.** The backend's `message` is
  English prose for a log and may be reworded without the API version changing;
  `code` is the stable identifier. `ApiError` carries both, plus `details` keyed
  by field name.
- **No absolute API URLs.** The proxy makes them unnecessary, and a hardcoded
  origin is how a build ends up pointing at localhost.
- **Every failure is an `ApiError`.** `AxiosError`, timeouts and network faults
  are normalised by the response interceptor, so a screen handles one class:
  `status` (0 when nothing answered), `code`, `details`, `fieldError(field)`,
  `isUnauthenticated`, `isUnreachable`. A cancellation is re-thrown untouched, so
  TanStack Query still sees an abort rather than an error.
- **The bearer token is in memory.** `setAccessToken()` / `getAccessToken()` in
  `src/lib/api.ts`. Not `localStorage`: an admin token can sanction and ban, and
  a copy that survives a tab close is a copy that survives a shared machine.

## Checks

```bash
bun run build   # tsc -b && vite build
bun run lint    # oxlint
```
