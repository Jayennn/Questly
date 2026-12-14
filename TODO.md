# TODO

Open decisions and the state of the work around them. Sections marked done
record what exists in the codebase today; anything under "still missing" is not
implemented.

## Where this stands

The product loop is complete end to end: publish → apply → accept → start →
upload proof → complete → confirm → pay → rate, with escrow, withdrawals,
verification, moderation, sanctions, audit and the two clients over it.

**Pre-launch operational blockers.** None in code. What is left is a deployment
doing what `deploy/README.md` says:

| Item | Why it blocks a launch |
|---|---|
| Set the production environment | `DJANGO_DEBUG=false`, a real `SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, and the hardening block (`DJANGO_SECURE_SSL_REDIRECT`, `DJANGO_SECURE_COOKIES`, `DJANGO_SECURE_HSTS_SECONDS`, `DJANGO_BEHIND_TLS_PROXY`, `DJANGO_CONN_MAX_AGE`). `manage.py check --deploy` passes with them and fails without them. |
| Real gateway credentials | `XENDIT_MODE=live` refuses to start with a development key, and a development key in live mode is refused too. |
| Three private buckets | `KTP_BUCKET_NAME`, `EVIDENCE_BUCKET_NAME` and `AVATAR_BUCKET_NAME`, created by `minio-init` locally and by the deployment's own provisioning elsewhere. An absent bucket answers `503` on every upload. |
| Three timers | `questly-sweep` (5 min), `questly-reconcile` (30 min), `questly-maintenance` (daily). Without the first, no quest ever expires or auto-releases. `deploy/README.md` has the Railway equivalent: three cron services running the same commands. |
| A real WSGI server | `manage.py runserver` is not one; the deployment runs gunicorn (a dependency) behind a TLS-terminating proxy. |

**Post-launch enhancements**, in rough order of value:

1. **Account-owner inquiry** — `name_checked_by: provider` needs a bank API that
   answers "who owns this number". Today the check is a string comparison against
   a KTP, and the field says `identity` rather than pretending otherwise.
2. **Automated content classification for evidence.** `EvidenceModerator` is an
   interface with a deterministic local implementation; a real provider is one
   class. A person is the judge until then, which is why removal exists.
3. **Chat** (`E-39`/`E-40`/`E-46`/`E-67`) — the largest remaining product gap,
   and the reason message deletion has nowhere to live.
4. **Configured push delivery** — the inbox (`E-47`…`E-51`) is built and every live
   transition writes a notification, but `PUSH_DISPATCHER` ships as a local
   implementation that makes no network call. A deployment with an Expo
   credential supplies its own `PushDispatcher`; see the section below.
5. **Badges** — a `BADGE` catalogue and the awards behind it; `badges: []` is the
   honest answer until one exists.
6. **Location updates** (`E-32`/`E-33`) and **escrow read** (`E-21`).
7. **XP history cursor** — 20 awards and `has_more`, no cursor.
8. **`AUTH_USER_MODEL`** — until it is set, `/admin/` logs in against Django's own
   `auth.User` and cannot reach the accounts the API creates. The console in
   `admin/` is the real moderation surface, so this is tidying rather than a gap.

## Admin — sanctions and audit now exist

`account_status` was enforced by authentication and the apply gate from the first
commit, and nothing could set it: the product checked for a ban it could not
impose. Now:

| Endpoint | Effect |
|---|---|
| `POST /api/v1/admin/users/{id}/suspend/` | `active` → `suspended`; quests and escrow untouched |
| `POST /api/v1/admin/users/{id}/ban/` | `→ banned`; owned quests cancelled and refunded, held assignments released, pending applications closed |
| `POST /api/v1/admin/users/{id}/sanction/lift/` | `→ active`; `verification_status` untouched |
| `GET /api/v1/admin/users/` | every account, filterable, with the moderation fields; `IsAdmin`, and the public `GET /users/` is unchanged |
| `GET /api/v1/admin/audit-logs/` | append-only, filterable by actor, action, object |
| `manage.py expire_sanctions` | restores a suspension whose period ran out |

The console now uses all of it: `/verifications`, `/moderation`, `/users` (the
directory, over `GET /admin/users/`), `/withdrawals` and `/audit-logs`. What that
leaves below is kept because the reasoning still holds for the one part that is
missing — message deletion (needs chat).

## Identity verification — the document is stored; the bank inquiry is not

An Admin reviews a legal name, a 16-digit number and the uploaded KTP, and the
account becomes `verified` only when that Admin says the name matches the
document. What the platform still cannot answer is whether the *bank* agrees that
the account number belongs to that person: no account-inquiry call exists, so
`name_checked_by` reports `identity` and never `provider`.

Done:

| Piece | What |
|---|---|
| `POST /api/v1/admin/verifications/{id}/claim/` | exclusive, expiring lease — the authorization to read a document |
| `GET /api/v1/admin/verifications/{id}/` | full NIK **only** with the claim; the queue carries none |
| `name_matches_document` | required to approve, must be `true`; may stay null on a rejection |
| `retention_until` + policy object | 5 years from the decision, stated in E-06 and E-08 |
| `PENDING_MAX_AGE_HOURS` expiry | an undecided submission expires; the account returns to `unverified` |
| throttle | 3/day, the contract's value (was 10/hour) |

Stage B — the document — is **done**: `multipart/form-data` upload with
decode-and-validate from the decoded image, EXIF stripped by re-encoding, a
server-generated key, a private S3 bucket, a presigned URL for the claiming Admin
only, `ktp_document_viewed` on every issuance, `manage.py purge_orphan_objects`
for the residue, and `manage.py purge_expired_documents` so the retention deadline
it reports is one it keeps.

Stage C — **the saved bank account** — is done: a user adds destinations, each
checked against the approved `legal_name` at save time, and a withdrawal names one
by id instead of carrying a destination in its body. `name_checked_by` reports
`identity`, which is the true claim; `provider` is declared and unwritten, because
no account-inquiry call exists.

Still missing:

- **Account-owner inquiry.** `name_checked_by: provider` needs a bank or payout
  API that answers "who owns this account number". Until then the platform's claim
  is a string comparison against a KTP, and the field says so.

The storage access model was proved twice: against `versitygw` (bare URL `403`,
tampered signature `403`, expired URL `403`, signed URL `200 image/jpeg`) and,
since the MinIO image became pullable here, against the `docker-compose.yml`
container itself — `minio-init` creates both buckets and an upload through the API
is readable only through its presigned URL.

## Reports and moderation — done

| Endpoint | What |
|---|---|
| `POST /api/v1/reports/` | file a report; the target must already be visible to the reporter |
| `GET /api/v1/admin/reports/` | the queue, with per-status counts |
| `GET /api/v1/admin/reports/{id}/` | one report, reporter history, decisions |
| `POST /api/v1/admin/reports/{id}/forward/` | route it to the flow that can decide |
| `POST /api/v1/admin/reports/{id}/reject/` | judge it unfounded |
| `GET /api/v1/admin/quests/reported/` | quests with live reports, grouped |
| `GET /api/v1/admin/quests/{id}/` | one quest, fuzzy location, `deletable` |
| `DELETE /api/v1/admin/quests/{id}/` | soft-delete, refund only if it still holds |
| `GET /api/v1/admin/users/reported/` | accounts with live reports, grouped |
| `GET /api/v1/admin/users/{id}/moderation/` | one account, for judging a report |

Still missing from the Admin surface: message deletion (`E-46`, needs chat). The
review claim (`E-63`), the withdrawal queue (`E-65`) and the reconcile action
(`E-66`) all exist.

## Admin — the rest

**Verification review exists.** `POST /api/v1/users/me/verification/` opens a
request, `GET /api/v1/admin/verifications/` is the queue, and
`POST /api/v1/admin/verifications/{id}/approve|reject/` decides it. The `admin` role
is a field on `User`, read from the row on every request, so a demotion takes
effect immediately rather than when the token expires.

The first admin comes from `manage.py seed_admin`; every later one from
`manage.py set_role <email>`. There is no HTTP path to becoming an admin, and
there should not be.

The API can suspend, ban, lift a sanction, approve or reject a verification,
moderate a report, delete a quest, list accounts for an Admin and read the audit
log, and `admin/` is a console that uses every one of those routes. What is still
missing is a Django admin wired to this project's `User` — `/admin/` logs in
against Django's own `auth.User`, so the accounts the API creates cannot reach it.

### What blocks admin work

| Fact | Where |
|---|---|
| ~~`User` has no `role` field~~ — `role` exists and gates `IsAdmin` | `apps/users/models.py` |
| `AUTH_USER_MODEL` is unset, so `auth.User` is the only Django admin principal | `config/settings.py` |
| `admin.site.register(User)` exposes the table, but `/admin/` login uses `auth.User` — still true, and less consequential now that moderation is an API surface | `apps/users/admin.py` |
| ~~`GET /api/v1/users/` returns email and phone to any authenticated account~~ — **fixed**: the list now serialises the public shape only | `apps/users/views.py` |
| ~~`verification_status` exists with no submission, document, reviewer, or queue behind it~~ — done: submissions, a queue and approve/reject exist | `apps/users/enums.py` |
| ~~`account_status` exists with no endpoint that sets it~~ — done | `apps/users/views.py` |
| ~~**The Admin client is a scaffold**~~ — **fixed**: `admin/` has login, the verification queue, moderation (reports, quests, reported accounts), the withdrawal queue, the account directory, the audit log, and the health dashboard | `admin/src/` |

### Decisions to settle first

0. ~~**Verification has no way in.**~~ **Done.** The paragraph below is kept
   because it names the edge that made this the first thing worth building.
   `POST /api/v1/quests/` and
   `POST /api/v1/quests/{id}/apply/` both require `verification_status = verified`,
   and no HTTP path sets it — so every account registered through the API is
   permanently unable to publish or apply. The workaround is
   `manage.py seed_verified_users`, which seeds five verified accounts; the
   Bruno collection depends on it. This is the sharpest edge in the product: a
   freshly registered user can browse the Guild and nothing else, and only an
   Admin verification decision could change that. It is the first thing admin
   work should unblock.

1. ~~**Who is an admin?**~~ Settled: **(a) a `role` field on `User`** — one table,
   one login, no second principal to get authorization wrong in. The role is
   read from the row per request, not from the token, so a demotion cannot
   outlive its token.

2. ~~**How does an admin authenticate?**~~ Settled by the implementation: the same
   `POST /api/v1/auth/login/`, with `role` read from the `User` row on every
   request rather than carried in the token. A demotion therefore takes effect
   immediately.

3. ~~**What is in scope for the first cut?**~~ Done: list accounts, suspend/ban
   and lift, review a verification submission, and delete a quest with refund.

4. **Should `GET /api/v1/users/` become admin-only?** The PII leak is fixed — the
   list returns only the public shape — and the admin principal exists. What
   remains is that the `verification_status` and `account_status` filters let any
   authenticated caller infer moderation state from which accounts appear. That
   is now a one-line permission change plus a client update, not a missing
   capability.

5. ~~**Django admin or a separate SPA?**~~ A separate SPA: `admin/` is a React +
   Vite console (the design contract's choice) and it is built — login, the
   verification queue, moderation, the account directory, withdrawals, the audit
   log and a health dashboard. Django admin stays enabled but is disconnected from
   this project's `User` while `AUTH_USER_MODEL` is unset.

### Not decided, recorded so they are not forgotten

- Whether a suspended account may still read its own profile and wallet (the
  contract says yes, read-only; this build currently refuses authentication).
- Whether admin actions need an audit trail from day one, or can be added later.
- Whether `verification_status` should be derived from a submission row instead
  of being written directly, which is what makes approve/reject auditable.

## Gamification — the gate is open

`level`, `experience` and `trust_score` were written by nothing: every account
sat at level 1, 0 XP and a 0.00 score, while `POST /api/v1/quests/` accepted
`minimum_level` up to 50. A quest published with `minimum_level >= 2` therefore
held escrow and could never be applied to by anyone — verified, not inferred.

Now derived from stored events:

| Value | Source |
|---|---|
| `xp` | sum of `XP_TRANSACTION` amounts, awarded 10 per paid quest |
| `level` | highest `LEVEL_XP_THRESHOLDS` entry the total reaches |
| `trust_score` | `round_half_up(rating_percentage * 0.6 + completion_rate * 0.4, 2)` |

Done: E-52 (`GET /api/v1/gamification/me/`), E-53 (`/leaderboard/`), E-37
(`POST /api/v1/quests/{id}/rating/`), E-38 (`GET /api/v1/quests/{id}/ratings/`), and
`E-36` now returns the payout split and the Adventurer's XP.

Still missing:

- **Badges.** `badges` is an empty array; there is no `BADGE` catalogue, and an
  invented award would be worse than none.
- **XP history cursor.** The response returns the 20 most recent awards with
  `has_more`; `xp_cursor`/`xp_limit` are not built.
- **The nightly reconciliation pass.** `recalculate` is the function it would
  call, but nothing schedules it.
- **Backfill is a command, not a migration.** Quests paid before XP existed have
  no award, so an account with seven completed quests sat at level 1 while a new
  one reached level 2 from three — and the level gates applying. `manage.py
  backfill_xp` closes the gap and is idempotent; it is a command because it
  writes rows whose correct set is a data question, not a schema one.
- ~~**Ratings that close the loop.**~~ Done: E-30
  (`POST /api/v1/quests/{id}/application/cancel/`) and the T13 assignment timeout
  (`manage.py expire_assignments`) both write `withdrawn` / `timed_out`, so
  `cancelled_after_approval` is reachable and the completion half of the Trust
  Score moves. Both share `_close_assignment`, and `expire_quests` yields an
  `accepted` quest whose start window has closed to T13 so the two sweeps cannot
  record different application statuses for the same event.

## Money — implemented, end to end

Escrow needed three triggers and all three now exist:

| Trigger | Where |
|---|---|
| Release on confirmation | `POST /api/v1/quests/{id}/confirm/` — `completed` → `paid` |
| Refund on cancellation | `POST /api/v1/quests/{id}/cancel/` — `open`/`applied` → `cancelled` |
| Refund on expiry | `manage.py expire_quests` — overdue → `expired` |

What is missing is everything between the trigger and the money:

- ~~**No ledger.**~~ Done.
- ~~**`paid` moves no money.**~~ Done: confirming releases the escrow account
  into the Adventurer's net and the platform's commission.
- ~~**No balance check at publish.**~~ Done: publishing answers `402` when the
  available balance does not cover the amount.
- ~~**No withdrawals.**~~ Done: funds are reserved into clearing before asking
  the gateway, settled to external on success, and reversed on failure.
  Destination name must match the verified identity.
- ~~**No gateway.**~~ Done: Xendit QRIS payment requests drawn in the app, a
  verified callback, and `manage.py reconcile_top_ups` for a payment whose
  webhook never arrived.
- ~~**No auto-release.**~~ Done: `manage.py auto_release` pays a `completed`
  quest out once its stored `confirmation_deadline_at` (`completed_at` +
  `AUTO_RELEASE_HOURS`, 24 by default) has passed without the Quest Giver
  confirming, through the same `_release_and_pay` the confirm endpoint uses.
  `AUTO_RELEASE_ENABLED=false` makes confirmation strictly manual and is
  reported to clients as `confirmation_deadline.auto_release_enabled: false`.
  It is scheduled: `manage.py sweep` runs it, and `deploy/` carries the timers.

### Decisions to settle before building it

1. ~~**Ledger shape.**~~ Settled: double-entry, balances derived. A `balance`
  column cannot express a hold and hides an imbalance.
2. **Where the commission goes.** A `PLATFORM_COMMISSION` account is specified.
  Whether it is one account or one per period matters for reporting, not for the
  MVP.
3. ~~**Top-up before gateway.**~~ Done: `manage.py credit_wallet` funds a wallet
   with no external dependency, and the webhook will reuse the same posting.
4. ~~**Rounding.**~~ Settled: `split_commission` rounds the commission half-up
   and gives the net the remainder, so the two parts always add back to the
   amount.

### Deliberately not in scope yet

- ~~Gateway integration, webhooks, reconciliation.~~ Done for money in (Xendit QRIS)
  and money out (Xendit Payouts).
- ~~Withdrawal.~~ Done.
- ~~Escrow release on the 24-hour auto-release deadline~~ Done, as a command.
- ~~**Scheduling.**~~ Done: `manage.py sweep` runs the four internal transitions
  in the contract's order (T13 before T14), and `deploy/` carries systemd timers
  plus a cron file for both cadences. The gateway reconciliation is a separate
  unit, so an Xendit outage cannot delay a quest from expiring. The intervals are
  settings and a test fails if the deployed timers disagree with them.

## Known defects

None open. The one recorded here — `use-color-scheme.web.ts` calling `setState`
inside an effect — was fixed by reading the media query through
`useSyncExternalStore`; `bunx expo lint` is clean, and `bunx eslint .` reports
nothing outside a generated `.expo/types` file.

## Request correlation — implemented

The design contract's error envelope carries a `request_id`, and this build now
does too. `config/middleware.py` mints one per request (adopting a usable
`X-Request-ID` from the caller), puts it on `request.request_id`, returns it in
the response header, and the error envelope carries it as well.

`config/log_config.py` writes one JSON object per line with that id on every
record — including the `django.request` summary line, which Django writes after
the middleware chain has returned and which therefore reads the id from the
request the record carries. The formatter redacts bearer tokens, JWTs,
`password=`/`token=` pairs, presigned-URL signatures and 16-digit numbers before a
line reaches a file.

Two deliberate limits:

- **Not on success responses' bodies.** A `{success, message, data}` envelope is
  what a client parses; adding a correlation field there would make every screen's
  type a little wider for a value it never reads. The header carries it for
  anything that wants it.
- **Not a tracing system.** One id per request, no spans, no propagation beyond
  the boundary header. That is the scope the contract asked for.

## Withdrawal reconciliation — implemented (`E-66`)

`POST /api/v1/admin/withdrawals/{id}/reconcile/` resolves a payout the gateway
never answered. It is the one route in the wallet that moves money on a human's
decision, so it is shaped around evidence:

| Input | Why it is required |
|---|---|
| `outcome` | `succeeded` or `failed`. The operator read the dashboard; the platform did not. |
| `provider_reference` | The id the decision was read from, kept on the row and in the audit entry. |
| `reason` | 10–500 characters. The justification is the point. |

- **Only `processing` can be resolved.** A terminal row answers `409
  WITHDRAWAL_ALREADY_RESOLVED`: resolving it again is either a double refund or a
  settlement of money already returned.
- **The postings are the callback's.** `withdrawal_settle:{id}` and
  `withdrawal_reversal:{id}` are reused, so the ledger refuses a second posting of
  the same event even if two paths raced.
- **A late callback cannot double-apply.** `settle()` and `fail()` already ignore
  a terminal row. The one exception is a `REVERSED` callback — the bank credited
  and pulled it back — which is a real event and reverses whichever path decided.
- **Locking** is the withdrawal row first, then the owner's available account when
  refunding: the same order `request_withdrawal` takes, so the two serialize.
- The audit action is `withdrawal_reconciled`, naming the operator, the previous
  and new status, the reference and the reason. Never the account number.

`manage.py reconcile_withdrawals` still exists and is still the path that reads
the gateway. The admin action is for the rows the gateway will not answer.

## Quest completion evidence — implemented (`E-34` / `E-35`)

`POST /api/v1/quests/{id}/evidence/` stores a photo of the finished work;
`GET` on the same path lists them with short-lived signed URLs. And
`complete_work` **now requires at least one item** — the gap this closes is the
one that used to be recorded here, where the Adventurer asserted the work was done
and the Quest Giver was asked to release escrow on that statement alone.

| Concern | Decision |
|---|---|
| Storage | `EvidenceStorage` over `EVIDENCE_BUCKET_NAME`, a **separate bucket** from KTP. A prefix is a naming convention; a bucket is a policy, and an IAM principal scoped to one cannot read the other. |
| Validation | Format, size and dimensions from the decoded image; re-encoded, which strips EXIF — a photo of a doorstep must not carry the coordinates of the doorstep. |
| Moderation | A seam, not a pretence. `EvidenceModerator` is the interface, `LocalModerator` the shipped implementation (deterministic, offline), `EVIDENCE_MODERATOR` the setting. A flagged photo is still stored and still shown; a person is the judge. |
| Removal | An Admin removes an item; the object is deleted as well as the row filtered, so it stops being reachable rather than merely being hidden. |
| Read access | Quest Giver, assigned Adventurer, Admin. Anyone else gets `403 EVIDENCE_FORBIDDEN`. |

Known limits, stated rather than hidden:

- There is **no automated content classification**. The local moderator flags an
  image too coarse to show work and approves the rest. Anything beyond that is a
  person's judgement, which is why removal exists and why the interface is one
  method a real provider can implement.
- **Removal has a console surface.** The admin console's reported-quest panel
  lists the quest's photos and offers removal behind a required reason, against
  `POST …/evidence/{evidence_id}/remove/`; the object is deleted as well as the
  row marked, and the listing stops serving it.
- The orphan sweep now covers both buckets in one run
  (`manage.py purge_orphan_objects`), so a deployment with one timer sweeps KTP
  and evidence together.

## Quest confirmation on mobile (`E-36`)

The Quest Giver could confirm a payout only through the API. The quest sheet now
carries the action, beside the photos it is being asked to accept.

| Concern | Decision |
|---|---|
| Gating | `canConfirmCompletion` in `mobile/src/lib/completion.ts`: owner **and** `completed`, nothing else. An `in_progress` quest has no payout to release and a `paid` one has already released it; offering the button would be offering a 409. |
| Two steps | The first press opens a confirmation card naming the amount and saying the release is final; the mutation fires only from the second. One stray tap on a screen full of photos must not move money. |
| Footer | `footerAction` (same module) replaces the sheet's local mapping: "Your quest" while the quest is live, then the real status — so a paid quest does not sit under a footer that reads as if nothing happened. |
| Invalidation | Quest detail, the whole `["quests"]` prefix (history on both sides, the Guild, the evidence listing), and the ledger — the giver's held balance drops and the Adventurer is credited. |
| Feedback | The success panel reads the split out of the response (`payment_amount`, `adventurer_net`, `platform_commission`) rather than restating the price, and outlives the action so it is still there after the refetch flips the quest to `paid`. |

Known limit: the payout amount shown before confirming is the quest's
`payment_amount`; the commission split is only known after the server computes it,
so it is shown in the success panel rather than predicted.

## Two-way ratings on mobile (`E-37` / `E-38`)

The loop's last step had an API and no screen. A `paid` quest now carries a
rating section in the quest sheet, below the completion photos — the evidence of
the work being rated.

| Concern | Decision |
|---|---|
| Gating | `canRateQuest` in `mobile/src/lib/ratings.ts`: participant, `paid`, window open, not yet rated. Every one of those is a server fact — `window.is_open` and `window.my_rating_submitted` come from the read, not from arithmetic on the device clock. |
| Placement | The form replaces itself with the submitted rating once the server reports it, and never comes back: a second submission is `409`, not an edit. |
| Received feedback | Shown in every state. A rating is visible to both participants as soon as it is submitted; hiding the counterparty's until you write yours would invent a double-blind delay the specification does not have. |
| Comment | Optional, `maxLength` at the server's 500, live counter, and the same trimmed length the server stores. |
| Localisation | `RATING_INVALID`, `RATING_ALREADY_EXISTS`, `RATING_WINDOW_CLOSED`, `QUEST_NOT_RATEABLE`, `QUEST_NO_ASSIGNED_ADVENTURER`. |
| Profile | The rating average from `trust_score_components` is shown beside the Trust Score, hidden at `0.00` — that is the API's answer for an account nobody has rated, and printing it would read as a score somebody gave. |

## In-app map & route UI on mobile

The map was the last client gap on the quest lifecycle: the Guild had no
pins, publishing took coordinates from nowhere, and the sheet showed a
coordinate string. All three now run inside Questly, with no paid map key.

| Concern | Decision |
|---|---|
| Platform split | `src/components/map/quest-map.native.tsx` (`react-native-maps`) and `quest-map.tsx` (Leaflet + OSM raster tiles), both against `QuestMapProps`. `react-native-maps` is never imported on web — its native modules break the Metro web bundle. |
| Leaflet import | Loaded inside an effect, not at module scope: it touches `window` at import, and `app.json` sets `web.output: "server"`. The documented exception to static imports. |
| Privacy | `questMapTarget()` reads `location.precision` from the payload. Precise → exact pin + route; fuzzy → published centre + the server's `radius_m` ring. Nothing branches on `my_role`; the client cannot draw a coordinate the server withheld. |
| Route | OSRM public demo server (`router.project-osrm.org`, no key) parsed from GeoJSON with the `[lng, lat]` flip; a straight line plus Haversine distance when it fails or times out, labelled as such rather than hidden. |
| External maps | Google's keyless `maps/dir/?api=1` link, offered as the secondary action for voice turn-by-turn only. |
| Guild | List/Map toggle over one query. Category chips are server filters; radius is displayed, not adjustable (`radius_km` is fixed at 2 km); the search box filters the fetched page because the listing has no text parameter. |
| Publish | New `/publish` screen with `LocationPickerMap`; coordinates come only from the picker, rounded to six decimals, and submit stays disabled until a pin exists. |
| Sheet | Read-only mini-map under Location; tapping it or its badge opens `/quest/[id]/route`. |
| Deferred | `E-32`/`E-33` live location tracking. The map reads one foreground fix; it does not stream positions. |
| Unverified on device | Neither renderer has been run on an iOS or Android build here. The web renderer is verified end to end; the native one is type-checked and linted only. Android needs a Google Maps API key for tiles in a real build. |

## In-app notifications (`E-47`…`E-51`)

The inbox exists. What follows is what it does, what it deliberately does not, and
the one emitter the contract does not name.

| Concern | Decision |
|---|---|
| Storage | `NOTIFICATION` (recipient, type, `payload` JSON, `read_at`, `created_at`, `seq`) and `PUSH_DEVICE` (one row per token, unique across the platform). `seq` comes from a PostgreSQL sequence via `db_default`, so the database assigns the watermark and returns it on insert. |
| Listing | Cursor pagination exactly as §3.7 specifies: a signed payload carrying the last `seq` and a fingerprint of the filter set, `CURSOR_TTL_HOURS` (24), `400 INVALID_CURSOR` for a tampered or expired cursor, `400 CURSOR_FILTER_MISMATCH` for one from another view. `after_seq` is the polling watermark and composes with it. |
| Ownership | Every queryset starts from `recipient=request.user`. Another account's id is `404 RESOURCE_NOT_FOUND`, never `403`. |
| Emission | `notify()` is called inside the domain service, in the caller's transaction. A rollback leaves no row; the push waits for `transaction.on_commit`. `notify` never raises, so a notification cannot fail a quest, a payout, or a rating. |
| Types emitted | 15 of the contract's 17. `new_message` and `message_removed` are declared and unproduced because chat is not built. |
| Push | `PUSH_DISPATCHER` resolves a `PushDispatcher`; `LocalDispatcher` logs at DEBUG and returns. No network call in a test or a local run. Same seam shape as `EVIDENCE_MODERATOR`. |
| Mobile | A bell with a live badge on Home and Explore, an inbox at `/notifications` with All/Unread filters and mark-all, and a deep link per type. The badge is a one-row poll (`limit=1`) every 60 seconds; there is no server-push transport for API state, by design. |
| Not built | A per-type preference toggle. `E-47`…`E-51` define device registration, not opt-outs, and a switch with no endpoint would be a control that lies. |
| Known gap | A ban (E-60) releases the assignments the banned account held, which reopens those quests, but §16.2 names no type for "your assignment ended because the other party was banned". No type was invented; the Quest Giver sees the quest on the board. |
| Unverified | Push delivery against a real Expo project. The seam, the device rows and the dispatch path are tested with a recording dispatcher; no credential exists here to test the provider itself. |
