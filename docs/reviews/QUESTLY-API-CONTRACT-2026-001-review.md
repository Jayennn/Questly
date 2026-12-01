# Questly API Contract Review

## Review decision

**Verdict: Changes required before implementation sign-off.**

The contract has broad resource coverage, but its financial accounting invariant is mathematically inconsistent and its withdrawal failure model can reimburse funds that may already have left the platform. Several authorization, privacy, lifecycle, and moderation rules also have mutually incompatible interpretations. Endpoint inventory completeness must not be mistaken for implementation readiness.

This review contains **23 findings: 2 Critical, 14 Major, 4 Minor, and 3 Observations**. Critical findings concern fund integrity; Major findings block reliable implementation of a required behavior or security boundary. Minor findings concern interoperability and lower-impact consistency. Observations distinguish acknowledged product decisions and modeling debt from defects introduced by the contract.

The API contract was reviewed without modification. This is a document-level review, not an implementation security audit or a claim that runtime tests passed.

## 1. Sources and method

Sources, in descending authority:

- `docs/QUESTLY-SPEC-2026-001.md`, version 2.1: reviewed in full.
- `docs/QUESTLY-ERD-DESIGN.md`: all three views and cross-view invariants.
- `docs/QUESTLY-API-CONTRACT-2026-001.md`, version 1.0, draft for review: all sections.
- `diagram/sequence-diagram/SD-001 - Registrasi.puml` through `SD-020 - Membuat Laporan.puml`: behavioral flows reviewed from source, not potentially stale PNG exports.
- `docs/QUESTLY-IMPL-2026-001.md`: supporting implementation decisions and user stories; it does not override the approved specification.

In findings below, **API**, **Spec**, **ERD**, and **IMPL** refer to those files. Line ranges refer to the reviewed versions. Each finding separates observed text from its likely implementation consequence. Where the specification itself is ambiguous, the recommendation requests an explicit owner decision rather than silently adding a new product rule.

Baseline API SHA-256:

`04ca186c073d2b31fe00f6eb7027803638f03f52a00fda3f291e5ed0a67f5a51`

A read-only verification script, `docs/reviews/verify_api_review.py`, checks the endpoint inventory, requirement rows, report findings, source hash, and the numerical counterexamples used below. It does not implement or test the proposed service.

## 2. Coverage assessment

| Review area | Assessment | Findings |
|---|---|---|
| Resource and FR coverage | E-01 through E-61 exist uniquely; all 42 FR identifiers appear in the traceability matrix. Every logical ERD entity is represented, but representation does not prove semantic completeness. | R-12, R-13, R-23 |
| Actors and authorization | Ownership, contextual roles, and live account checks are a good foundation. Verification decisions can overwrite sanctions; Admin login and lifecycle gates are incomplete. | R-05, R-14 |
| Verification gating | Creation, application, top-up, and withdrawal explicitly require verification. Pending-review replacement and moderation interactions contradict each other. | R-05 |
| Quest transitions | Happy path and Accepted → Open are explicitly present. Multiple applicants, deadline races, cancellation eligibility, and start semantics are unresolved. | R-06, R-07, R-08 |
| Escrow and financial reliability | Atomic confirmation and row locking are specified, but the accounting identity fails even on publication. Gateway failures and retry semantics are incomplete. | R-01–R-04, R-11 |
| Deferred auto-release | Correctly disabled by default, with no HTTP trigger. Existing diagram still starts an unconditional timer. | R-18, R-21 |
| KTP and location privacy | Private objects, signed URLs, and audit on KTP URL issuance are positive. Retention and precise-location exceptions are not safe or fully specified. | R-09, R-10 |
| Requests, responses, validation, errors | Shared envelopes and stable error codes help. Contradictory schemas, enums, examples, and error ordering remain. | R-14, R-17, R-19 |
| Pagination, filtering, polling | Mechanisms are present but ordering, continuation, and polling updates are insufficiently defined. | R-16, R-20 |
| Out-of-scope features | No dispute, bidding, force-release, multi-assignee, or subscription endpoint is introduced. Some absence claims overstate actual behavior. | R-22 |
| Sequence-diagram alignment | Core paths largely match. Not all deviations are acknowledged, and some claimed diagram statements are not present in source. | R-18 |

## 3. Findings

### R-01 — Critical: The ledger conservation invariant contradicts the prescribed hold entries

**Evidence:** API §7, line 861; §9.1, lines 1125–1129; E-22, lines 1250–1253. ERD View 2, lines 179–186, and cross-view invariant 4 require an auditable movement history. IMPL lines 165–167 derive both balances from mutations.

The contract writes only an `escrow_hold` debit when moving available funds to held funds, yet requires `sum(credits) - sum(debits) = available_balance + held_balance` for every wallet. Executed counterexample: after a 60,000-rupiah top-up and a 50,000-rupiah hold, ledger credits minus debits are 10,000, while available plus held is 60,000. The invariant is false before any payout occurs.

Release decreases the giver's held balance without an explicit corresponding giver ledger movement. A commission credit is assigned to a platform account that has no defined identity or ledger ownership model; ERD `WALLET_TRANSACTION.wallet_id` points to a user wallet, and the API says wallets are created only at registration.

**Impact:** Implementers cannot satisfy the stated balance equations and movement rules simultaneously. Reconciliation and tests may either fail or silently validate the wrong balance.

**Required correction:** Specify one coherent accounting model: typed available/held deltas, or balanced entries across explicit available, escrow, platform, and external accounts. Define the platform account and the aggregation equations. If holds are instead authoritative for held balance, explicitly state that departure from the mutation-only design. Cover publication, payout, refund, withdrawal, and reversal with complete entry tables.

**Acceptance test:** At the escrow-service seam, replay top-up → hold → release and top-up → hold → refund. Assert available/held values, conservation across all accounts, commission, and an unchanged ledger on transaction rollback. Test concurrent confirmation/refund attempts and odd payment amounts.

### R-02 — Critical: Withdrawal timeout and asynchronous settlement have no safe reconciliation contract

**Evidence:** E-18, API lines 1007–1041; E-19, lines 1043–1051. SD-006 lines 113–131 gives a gateway result before changing the balance; the contract instead debits before the call and returns `202 processing`.

The contract states that gateway failure produces a compensating credit, but does not distinguish a definite rejection from an unknown outcome after a timeout. No payout callback, reconciliation worker, stable provider payout identifier, or exactly-once reversal rule is specified. E-20 is expressly a top-up handler and cannot resolve withdrawals. The `503` text says the balance is untouched, whereas the side effects describe a persisted debit followed by a reversal.

**Failure scenario:** The gateway accepts a payout, the response is lost, and the backend interprets the timeout as failure and refunds the local wallet. The user can then spend or withdraw those funds again while the original payout completes.

**Required correction:** Define committed local reservation/debit, provider idempotency identity, submission boundary, and `unknown`/reconciliation behavior. Do not reimburse an uncertain payout until definitive provider evidence establishes failure. Define how processing withdrawals reach terminal states, how callbacks or polling are authenticated, and how duplicate/conflicting outcomes are handled. A synchronous sandbox implementation is acceptable only if explicitly distinguished from the asynchronous contract.

**Acceptance test:** Simulate timeout before acceptance, timeout after acceptance, callback before HTTP response, duplicate success/failure, and process restart. Assert one external payout and at most one compensation, with no premature credit.

### R-03 — Major: The top-up webhook acknowledges unresolved settlement and lacks a provider boundary

**Evidence:** API §8, lines 1063–1109; Spec §2.2 selects Midtrans or Xendit sandbox; FR-006/007 require gateway integration.

The contract invents one raw-body HMAC/header/timestamp scheme and a normalized body without identifying the chosen provider or an adapter that produces this format. This is not evidence that either gateway supports that wire contract. `currency` appears in the example but is not validated in the field table. The timestamp is a separate header but only the body is described as signed.

More importantly, a valid success arriving after local `expired` is explicitly acknowledged and discarded even though the prose admits the gateway may settle it. Success after `failed` is also ignored. This prevents duplicate credits but does not account for real late or reordered settlements. Unknown references receive a final acknowledgement without a specified durable reconciliation path.

**Required correction:** Define the selected provider's verified external contract or label this an internal adapter schema, including authenticity, currency, event identity, status progression, and replay semantics. Specify reconciliation/refund treatment for late settlement and unknown references; do not equate “acknowledged” with “financially resolved.”

**Acceptance test:** Provider sandbox fixtures for valid/invalid signatures, wrong currency/amount, reordered notifications, delayed settlement, unknown reference, and repeated successful delivery. No provider-specific compatibility was live-tested in this review.

### R-04 — Major: Client idempotency has no implementable persistence or security scope

**Evidence:** API §3.9, lines 276–279; E-16 lines 976–980; E-18 lines 996 and 1038–1040; ERD `WALLET_TRANSACTION.idempotency_key` is unique.

The global rule stores the key on a ledger row or quest, but a pending top-up explicitly has no ledger row. No operation record, key scope, expiry, in-flight response, payload canonicalization, or collision handling is defined. Provider references and client keys also share the ledger key namespace without namespacing. The contract does not say whether authentication and ownership are rechecked before replaying a stored response.

**Impact:** Concurrent identical requests may create duplicate external operations; unrelated users or operations can collide, and careless global replay can expose another caller's response.

**Required correction:** Define durable operation records keyed by authenticated principal, operation, and client key, plus request fingerprint, status, and replay policy. Define how top-up creation is recorded before credit exists, and use disjoint identities for provider events and generated ledger movements. Preserve ownership checks before replay.

**Acceptance test:** Same-key concurrent calls, cross-user and cross-endpoint reuse, changed payload, network retry after commit, in-flight retry, and gateway reference collision. Assert no duplicate resource or payment.

### R-05 — Major: Verification review can erase suspension or ban state

**Evidence:** API lines 148–151, 588, 734–739, 762–767, 2472–2475, and 2495. Spec §4.5 separates verification permissions from sanctions.

E-09 and E-10 only test whether the submission has already been decided. They unconditionally write `account_status = verified` or `unverified`. A pending applicant can be suspended while their review remains pending; later approval restores transaction access without any suspension-lifting operation. A pending submission can also outlive a subsequent ban. Additionally, the gate allows replacing a pending submission, but E-05 returns `VERIFICATION_ALREADY_PENDING`; E-60 omits `pending_review` from ban-eligible states.

**Required correction:** Separate sanction state from verification state, or define an explicit precedence and transition table that preserves sanctions during review. Lock/recheck both account and submission on concurrent decisions. Choose either replacement or rejection of pending submissions, and define ban eligibility for every account status.

**Acceptance test:** Submission → suspension → approval/rejection must retain the sanction. Race sanction with approval, and submit twice concurrently. A verification action must never act as an undocumented unban/unsuspend.

### R-06 — Major: Multiple-applicant behavior is internally impossible under the advertised preconditions

**Evidence:** API T2, lines 355–358; E-23 line 1280; E-26 lines 1424 and 1432; E-28 lines 1474 and 1491; E-29 line 1526. ERD View 1 permits many applications; SD-009 lines 109–129 admits only Open, while SD-010 lines 109–111 anticipates other applicants.

The first application changes the quest to Applied. Browsing then excludes it and E-26 rejects any non-Open quest. Nevertheless E-26 says a second application leaves it Applied, and approval/rejection specify behavior for multiple undecided applicants. A concurrent race is not a legitimate way to implement this feature.

**Required correction:** Obtain a single product decision for application acceptance and Guild visibility while Applied, then align the specification/diagram amendment and API. The contract cannot claim both strict Open-only application and ordinary multiple-applicant selection. Define a linearizable apply/approve/reject/cancel policy and application uniqueness.

**Acceptance test:** Apply as A, then as B sequentially; reject A while B is pending; approve B; race two applications with approval. The chosen expected responses must be stated in the contract.

### R-07 — Major: Cancellation eligibility and deadline enforcement are underspecified

**Evidence:** API E-25 line 1347; T10 lines 1362–1365; E-26 lines 1416–1435; E-30 lines 1559–1568; E-31 line 1600; G-8 line 2916. Spec §5.5 and IMPL story 29 allow cancellation before approval, while Spec §6.1 lists only Open → Cancelled.

An Applied quest has no approved Adventurer, yet the giver cannot cancel it. This exposes a source-level mismatch between business prose and transition table that needs acknowledgement rather than the assertion that only acceptance prevents cancellation. The contract also hides expired Open quests from browsing but never explicitly rejects direct application after `expires_at`; the five-minute sweep leaves a race window. Reopening after cancellation beyond the deadline returns `reopened: true` although the Guild immediately hides the quest.

The explicit start call is supported by IMPL and SD-011, but automatically calling it merely on opening the screen can remove the only cancellation opportunity. Spec §6.1's automatic-start wording cannot be declared reconciled without deciding when Accepted is a meaningful user-visible state.

**Required correction:** Record decisions for Applied cancellation/expiry and post-deadline reopening. Enforce deadlines and current state atomically in mutations, not only listings. Clarify explicit start versus client auto-start without introducing an In Progress cancellation or dispute flow by assumption.

**Acceptance test:** Apply exactly at/after expiry before the sweep; race expiry with apply; cancel before approval in Applied; cancel an Accepted assignment after its deadline; open the accepted screen without consenting to start.

### R-08 — Major: Reassignment chat isolation and cancellation access contradict the ERD and each other

**Evidence:** API E-28 line 1493; E-30 lines 1565–1566; E-39 lines 1871, 1895, 1900; E-40 lines 1904 and 1922; D-1 line 2887. ERD line 19 is one quest to exactly one conversation. Spec §5.4 requires the previous Adventurer's chat access to close.

The contract alternately promises one conversation per quest and one per assignment. D-1 correctly flags the cardinality change but does not define an accepted assignment relation or routing rule: `/quests/{id}/chat` has no conversation selector. Cancellation says old messages become read-only, whereas the read endpoint requires the currently accepted Adventurer and a quest state incompatible with the immediate Open state. E-39 also says Completed chat remains writable until Paid, while E-40 permits writes only in Accepted/In Progress.

**Required correction:** Approve an assignment/conversation model and define immutable participants, active routing, history visibility, and full revocation for the former Adventurer. If read-only historical access is desired, it requires an explicit interpretation of the locked “chat access closed” rule. Choose one Completed-state send policy and make `is_read_only` truthful.

**Acceptance test:** Accept A, exchange messages, cancel A, accept B. A must not access B's chat or location, B must not read A's chat, and the giver must see only the intended conversation. Test sends and reads in Completed and Paid separately.

### R-09 — Major: Precise-location access and deletion contain unauthorized exceptions and inference risks

**Evidence:** API §3.4 line 131; E-24 line 1319; E-32 line 1629; E-36 line 1760; E-55 lines 2366–2375; E-56 lines 2410–2417. ERD invariant 7, line 335, allows precise location only after approval and only to the two participants. Spec privacy NFR, lines 452–454, requires deletion after completion.

E-55 exposes a precise point to an Admin even for an Open quest, contradicting both the ERD and the global participant-only rule. The contract does not list this as a proposed exception. Location deletion is deferred until Paid, but Completed can last indefinitely while auto-release is disabled. Whether “completed” in the NFR means Completed or the terminal Paid state must be resolved explicitly. Admin soft deletion has no location deletion step.

Guild queries use caller-controlled coordinates and exact spatial predicates with narrow distance filters. Even if responses show a fuzzy point, repeated proximity queries may reveal the underlying point; fuzzy display alone is not a complete location privacy boundary. The contract does not specify stable fuzzing across reads or protections against this inference.

**Required correction:** Remove the Admin precise-location exception or obtain an explicit approved privacy amendment. Define retention/deletion for every lifecycle outcome, including moderation deletion and indefinitely Completed quests. Specify which geometry drives public filtering and a threat model for repeated queries while preserving the locked search-radius decision.

**Acceptance test:** A viewer, former assignee, and Admin cannot obtain unauthorized coordinates through any DTO. Verify stored point/history deletion at the agreed transition, including after a failed deletion job. Probe repeated distance-filter requests in privacy tests.

### R-10 — Major: KTP limited retention is absent and reviewer-only access is not operationally defined

**Evidence:** API §3.11 and E-05–E-10, especially lines 673, 707, and 711; Spec line 454; IMPL line 195.

KTP images are private and signed-URL issuance is audited, which is good. However, no retention duration, purge trigger, deletion SLA, or handling of expired documents is specified. A ten-minute signed URL limits a link's validity, not the lifetime of the stored identity document. E-08 says only the Admin currently reviewing may access it but defines only an Admin-role check; no reviewer assignment, claim, or status restriction establishes that condition.

**Required correction:** Specify a limited retention policy for pending, approved, and rejected KTP objects, orphan uploads, and retained metadata. Define how reviewer authorization is established and what the endpoint returns once the object is purged. Explicitly prohibit logging signed URLs and caching identity images beyond policy. Do not invent a retention period without owner approval.

**Acceptance test:** Unauthorized or non-reviewing principals cannot obtain a document URL. After retention expiry, issuance fails safely and the object is inaccessible, while minimum audit metadata remains.

### R-11 — Major: Admin quest deletion can be interpreted as refunding an already refunded hold

**Evidence:** API T12 line 366 and matrix line 2574 allow only Open/Applied. E-56 lines 2405–2417 excludes Accepted/In Progress/Completed/Paid and already-deleted records, but does not exclude Cancelled or Expired; its side effects unconditionally refund.

A cancelled or expired quest is retained for history with an already-refunded hold. An implementation following E-56's local error list could delete it and insert a second refund. The state matrix would reject that operation. Both are presented as normative.

**Required correction:** State an explicit allowlist of deletion states and an atomic guard that only `held → refunded` produces money movement. Define duplicate calls and already-refunded resources. Align refund locking with confirmation, cancellation, and expiry, including deletion of location data and report target validation.

**Acceptance test:** Admin delete after cancellation/expiry and repeated delete must never credit twice. Race deletion with approval and the expiry sweep, asserting exactly one terminal hold transition.

### R-12 — Major: Forwarded user reports cannot reach the promised resolved state

**Evidence:** API E-44 line 2097; E-59/E-60 request and effects, lines 2456–2503; ERD `MODERATION_ACTION.report_id`, lines 280–286.

Forwarding promises that the destination decision resolves the report. Suspend and ban accept only user-level inputs (and ban's session policy), have no `report_id`, and do not resolve any report. Multiple reports may target the same user, so the backend cannot infer which report the Admin decided. E-56 accepts an optional report ID without specifying target/status validation; E-46 validates the target but does not clearly prohibit resolving a previously handled report.

**Required correction:** Define report-to-action linkage and the disposition of other open reports for the same target. Specify whether standalone moderation actions have a nullable report relation, and validate target identity and current status atomically. Align DTOs, action enums, audit rows, and reports' terminal states.

**Acceptance test:** Forward a user report, suspend/ban from that flow, then read the same report and its action history. Test wrong-target and already-resolved report IDs without altering unrelated reports.

### R-13 — Major: Gamification outputs cannot be reproduced from the documented formula and event model

**Evidence:** API E-30 line 1568; E-37 line 1822; E-52 lines 2269–2283; G-1/G-2/G-9 lines 2909–2917; E-36 lines 1759–1764.

G-9 honestly identifies the scale issue, but normative examples still show scores inconsistent with the stated formula: `4.70 × 0.6 + 94.00 × 0.4` evaluates to **40.42**, not **87.40**; the documented maximum is **43.00**. E-30 describes completion rate as a fraction, while E-37 defines it as a percentage. First-time users with no completions require a zero-denominator policy; the promised score decrease on every cancellation is not guaranteed at the floor.

Successful payment changes the completed-quest count, but recalculation is specified only on rating and cancellation. An unrated successful quest can therefore leave stale completion rate and Trust Score. This issue is inherited partly from IMPL, so it needs a source decision. XP/level are duplicated in USER and USER_GAMIFICATION without a synchronization rule, and no behavior is specified for level progression when thresholds remain unset.

**Required correction:** Decide scale, rounding, zero-history behavior, successful-completion updates, authoritative aggregate storage, and unset-threshold behavior. Correct examples without silently changing locked weights. Configuration placeholders do not replace a defined runtime policy.

**Acceptance test:** First success without rating, first cancellation, mixed success/cancellation, both rating directions, repeat confirmation, concurrent rewards, and missing threshold configuration. Every exposed score must be reproducible from exposed components.

### R-14 — Major: Authentication and account gates do not define a single usable Admin or suspended-user contract

**Evidence:** API lines 114–115, 146–159, 467–490, 500–506, 2487–2500.

The global rule rejects tokens in request bodies, while E-03 requires the refresh token in a body. E-02 both lists suspended login as `403` and says login is allowed; its final explanation even permits withdrawing earned money, contradicting the suspension gate. The same login shape promises user gamification fields and `wallet_available_balance`, yet an Admin explicitly has no wallet and no Admin login variant is defined.

E-60 accepts `session_policy=keep_current` and refers to a missing explanatory note, while every outstanding banned token must be rejected. The account gate does not enumerate approval, rejection, start, confirmation, or cancellation, leaving money-moving completion dependent on inference rather than an explicit rule. Approval also lacks an explicit recheck that the selected applicant remains eligible after applying.

**Required correction:** Make refresh a narrow explicit exception; define user/Admin login schemas and role provisioning boundary; remove contradictory suspended login/withdrawal behavior. Define the banned-session policy consistently and a complete mutation permission matrix, including counterparty eligibility at assignment. Preserve restrictions without inventing an unsafe settlement override.

**Acceptance test:** Admin login/logout/refresh, suspended login/read/withdraw/confirm, banned existing access and refresh, and approval of an applicant suspended after applying.

### R-15 — Major: Image moderation fallback and upload semantics are not implementable as stated

**Evidence:** API lines 297–301 and 343–346; E-12 line 816; E-34 lines 1667–1697; E-40 lines 1911–1930. Spec FR-025–027 and IMPL lines 195–197.

The global upload section says only KTP and evidence are uploadable, but profile and chat images are also supported. The global moderation section lists only evidence images, while E-40 also moderates chat images. A keyword fallback is asserted for all moderation without defining how it evaluates binary image evidence. The contract also exposes `moderation_engine` to the Adventurer although the global rule restricts it to Admin reads.

**Required correction:** Specify per-content-class moderation, including an explicit safe/simulated image fallback for the course MVP. Distinguish service timeout from content rejection, and document storage cleanup when upload succeeds but the database transaction fails. Reconcile global upload rules with avatars and attachments. One accepted proof is a proposal, not a consequence of the one-Adventurer rule.

**Acceptance test:** Image moderation unavailable, text fallback available, storage write failure, database failure after object write, and concurrent proof uploads. Never claim an image passed moderation solely because a text keyword filter found nothing.

### R-16 — Major: Polling can lose same-second messages and never propagate moderation changes

**Evidence:** API timestamp precision, line 286; E-39 lines 1873–1898; E-46 lines 2147–2150; E-52 line 2278.

`since` excludes messages with `sent_at` equal to the last seen timestamp, but timestamps are second-precision. Messages created later in that second can be missed permanently. `after_id` is a UUID v4, so it needs a server-side ordering lookup and deterministic tie-breaker, not lexical UUID chronology. The contract leaves that lookup, cross-conversation validation, parameter precedence, and page draining unspecified.

Polling only new messages also does not return a tombstone for an older message deleted by moderation, nor a later read receipt for an old message. The notification names message removal but has no per-type payload or required refresh behavior.

**Required correction:** Define a stable total ordering and opaque continuation watermark, inclusive-overlap/deduplication semantics if `since` remains, and how clients receive updates/deletions/read receipts. Specify the meaning of `mark_read` and exactly which returned/rendered messages it affects. A simple explicit refresh strategy is acceptable; WebSocket is unnecessary.

**Acceptance test:** Multiple same-second messages, concurrent inserts across page boundaries, a deleted message behind the cursor, stale and foreign `after_id`, and reconnect after missed notifications. No lost or cross-conversation messages.

### R-17 — Minor: Shared schemas and validation rules contain contradictory details

**Evidence and correction targets:**

- API §3.12 and E-15 omit `withdrawal_reversal` from the enum/filter despite E-18 requiring it. `report_forwarded` and `session.refresh_replay` are written but are absent from the corresponding action/filter catalogue. Complete enum/read coverage.
- §7 promises a ledger aggregation range on every balance response; E-14 supplies none. Define it or remove that promise.
- §3.8 uses `status=OPEN,APPLIED` while wire enum values are lowercase. Specify case sensitivity consistently.
- §3.6.3 promises 404 for unrelated private-resource callers, while several endpoint lists use 403 for nonparticipants. Document intentional exceptions or unify the rule.
- E-26 says its error list follows SD-009 ordering, but the diagram checks quest state before level. Define precedence for multiple failing conditions; include moderation failure for its moderated optional message.
- E-34's duplicate proof errors overlap (`QUEST_NOT_IN_PROGRESS` versus `EVIDENCE_ALREADY_SUBMITTED`); define which wins on retry.
- The Authorization header table is malformed at line 93. E-11/E-23 and the verification queue cross-references are also inaccurate at lines 403, 597, and 1165.

**Acceptance test:** Generate schema fixtures for every enum, error, and documented response variant; ensure every emitted action is queryable and every reference resolves to its actual operation, not merely an existing endpoint ID.

### R-18 — Minor: Sequence-diagram deviations are incompletely recorded and sometimes misattributed

The source-by-source reconciliation table in §4 below identifies discrepancies. Not every discrepancy is an API defect: the approved stack and KTP/auto-release rules override older diagrams. However, the API's claim that it cannot contradict diagrams is too strong, and its deviation register is incomplete.

In particular, SD-011 source does **not** say start is automatic; it shows a user pressing Start. Automatic wording comes from Spec §6.1. SD-018 source does **not** send message-removal notifications to both participants, although API §24.2 attributes that requirement to it.

**Required correction:** Record each deliberate deviation with its authoritative basis, distinguish proposal from source requirement, and obtain agreement for wire-level differences. Do not change higher-priority product decisions merely to match stale diagrams.

**Acceptance test:** Re-run the source comparison after amendments; each differing path, payload identifier, response code, or state transition has one explicit disposition.

### R-19 — Minor: Registration introduces an unregistered required field and an unsafe Unicode password boundary

**Evidence:** API E-01 lines 400–405 and §23 line 2863; Spec FR-001; SD-001 lines 84–92.

`full_name` is required at registration even though the specification and diagram identify email, phone, and password only. Adding a display name is reasonable, but it is not in the proposal register and rejects a client request that otherwise follows the documented registration flow. The 72-character password limit is described as derived from bcrypt, whose conventional input limit is byte-based; multibyte passwords can exceed that boundary despite satisfying a character count.

**Required correction:** Mark the name requirement as a deliberate proposal or move it to profile completion. Define the password encoding/byte policy and supported hashing behavior; reject unsupported input rather than silently truncating it. Do not imply that account identifiers are non-sensitive merely because registration must check uniqueness.

**Acceptance test:** Minimal registration, multibyte password at the supported byte boundary, and complete Unicode round-trip authentication.

### R-20 — Minor: List and filter contracts leave default ordering and continuation undefined

**Evidence:** API §3.7–3.8; E-23 lines 1269–1278; E-35/E-38; E-52 line 2278; E-53 lines 2295–2304; E-57 line 2425.

The global rule says all lists are paginated, but evidence, ratings, leaderboard, embedded histories, and badges do not consistently use either envelope or declare bounded exceptions. E-52 embeds an XP cursor without documenting an input parameter to retrieve the next page. Guild `sort=distance` is also the default for `mine` and `assigned`, where coordinates are optional. E-57 does not define its status/category domains or defaults. Cursor tie-breaking, invalid/expired cursor handling, changing filters between pages, and invalid range ordering are unspecified. Leaderboard prose says the last ISO week while its example uses the current week; it returns offset timestamps contrary to the global UTC-Z rule.

**Required correction:** Add explicit pagination exceptions, deterministic sort/tie-break rules, scope-dependent defaults, cursor validation, and continuation parameters. Define complete filter domains, range validation, and leaderboard window/timezone semantics.

**Acceptance test:** Equal sort values, changing filters/caller coordinates, no-coordinate history scope, malformed/foreign cursor, reversed ranges, XP history continuation, and weekly/monthly boundary fixtures.

### R-21 — Observation: Deferred auto-release is correctly represented, but the operational consequence remains unresolved

**Evidence:** API §21.1 and G-7; Spec §5.6 and §14.

The default is false, the proposed 48-hour value is labeled Deferred, and no HTTP trigger or Admin force-release exists. These are correct decisions. A Completed quest may remain held indefinitely; this is explicitly acknowledged, not a reason for the reviewer to introduce a settlement mechanism.

Before any future enablement, obtain the lecturer/owner decision and define treatment of already-overdue quests, configuration changes, and concurrent manual confirmation. The shared settlement path must protect XP, badges, notifications, and ledger effects from duplication. The mobile giver also needs a documented read surface for confirmation-deadline metadata; currently the clearest DTO is the uploader's E-34 response.

### R-22 — Observation: Excluded capabilities remain absent, but scope claims need narrower language

**Evidence:** API §2.2, §21.3; Spec §11.6 and §14.

No explicit dispute UI, force-release, bidding, multiple simultaneous Adventurers, voice/video, subscription, WebSocket, e-KYC, or KTM capability was found. This is a positive result. However, “there is no Admin endpoint that moves escrow” is false: safe pre-acceptance deletion refunds escrow. It should say no Admin endpoint force-releases payment for accepted work. “Server-push transport” should be limited to API real-time transport, not Expo notifications.

The absence of quest editing, account deletion, report history, sanction restoration, and a policy for banned-user funds is not automatically out-of-scope correctness; some are source gaps. Preserve the explicit open-question register and request decisions where needed, rather than adding new endpoint families in this review.

### R-23 — Observation: ERD amendments are necessary, but logical models need not enumerate every DTO field

**Evidence:** API §24.1; ERD preamble line 5 and all three views.

D-1 through D-6 are useful disclosures. Approval of those changes is still required: a contract cannot unilaterally override an authoritative cardinality. Additional mapping decisions remain for Admin/system principals, platform commission ownership, attachment storage, verification retention metadata, and authoritative user/gamification aggregates. The balance-column ERD versus ledger-derived IMPL distinction must also be made explicit.

Not every missing display field requires a new entity or endpoint; computed DTO projections are legitimate. The acceptance criterion is a complete persistence/derivation map for durable state, unique constraints, principal references, and privacy-sensitive storage, not a diagram bloated with every response property.

## 4. Sequence-diagram reconciliation

The following table covers all numbered sequence sources reviewed. “Aligned” means the principal flow is represented, not that all API edge cases are correct.

| Source | Comparison with API | Disposition |
|---|---|---|
| SD-001 Registrasi, lines 84–92, 112–122 | Same registration path and wallet creation. API adds required full name and automatic session issuance. | Record additions; R-19. |
| SD-002 Login, lines 112–127 | Diagram blocks suspended login; API prose permits read-only login, but its error table still blocks it. | Spec's distinction supports revising diagram; fix internal contradiction, R-14. |
| SD-003 Logout, line 102 | Diagram returns 200 with success; API E-04 returns 204. | Choose and record a wire-contract deviation, R-18. |
| SD-004 Ubah Profil, lines 92, 112–123 | PUT path and duplicate phone behavior align. Firebase Storage is superseded by S3-compatible storage. | Keep latest stack; update diagram later. |
| SD-005 Top Up, lines 109–139 | Callback path semantics align broadly. Diagram's backend-to-mobile result arrows need polling interpretation. | E-17 supplies polling; webhook reliability remains R-03. |
| SD-006 Penarikan Saldo, lines 113–134 | Diagram awaits result then debits; API reserves/debits first and returns asynchronous processing. | Reservation can be safer, but document deviation and resolve R-02. |
| SD-007 Membuat Quest, lines 103–144 | Verification, 402 insufficient balance, and publication/hold align. Prohibited category is mapped to content moderation. | Mapping is disclosed; atomic ledger still R-01. |
| SD-008 Mencari Quest, lines 81–86 | Open-only search and 2 km match; diagram uses shorthand lat/lon while API uses latitude/longitude. | Document wire parameter names; R-06 concerns Applied visibility. |
| SD-009 Mengajukan Diri, lines 107–129 | Open-only check agrees with precondition but not API's second-application promise; check order differs. | R-06 and R-17. |
| SD-010 Menyetujui Menolak, lines 101–129 | Diagram sends Adventurer ID; API sends application ID. Diagram deletes rejected application and reopens; API retains rejected record and conditionally stays Applied. | Retention is defensible; record identifier/state amendments explicitly. |
| SD-011 Upload Bukti, lines 84–92, 124–136 | Explicit Start call agrees with API endpoint; diagram starts an unconditional 2×24-hour timer. Firebase Storage is stale. | Spec Deferred rule overrides timer. Automatic-start attribution is wrong; R-07/R-18. |
| SD-012 Konfirmasi, lines 106–128 | Release, Paid, XP, audit, and tracking stop align. API makes these one transaction. | Positive atomic grouping; accounting remains R-01. |
| SD-013 Rating, lines 105–150 | Paid gate, 410 deadline, uniqueness, Trust Score update, and new-rating notification align. | Formula and concurrency require R-13. |
| SD-014 Kirim Pesan, lines 92–136 | Accepted gate and text/image moderation align in outline; diagram does not settle Completed/Paid send boundaries. | Decide state policy, R-08; image fallback R-15. |
| SD-015 Moderasi Quest, lines 119–141 | Open/Applied deletion refunds; Accepted-and-later refuses. | Align local E-56 error rules to this allowlist, R-11. |
| SD-016 Moderasi Pengguna, lines 111–141 | Suspend, ban, and reject paths match; diagram revokes ban sessions without exception. | Remove/define keep_current and report linkage, R-12/R-14. |
| SD-017 Melihat Laporan, lines 86–108 | Report category listing/detail flows represented. | Aligned at flow level. |
| SD-018 Menangani Laporan, lines 109–140 | Forward quest/user and delete-message paths represented. No participant notification is drawn. | R-12; message_removed is an API proposal, not a diagram mandate. |
| SD-019 Verifikasi Identitas, lines 89–103, 149–187 | Diagram permits KTM and uses Firebase/FCM; API correctly selects KTP, private S3 storage, and Expo. | Latest Spec wins; retention and sanction handling remain R-05/R-10. |
| SD-020 Membuat Laporan, lines 98–128 | Target check, active duplicate rejection, and creation align. | Preserve visibility checks and atomic uniqueness. |

FCM participants in older notification diagrams are superseded by Spec v2.1's Expo Push choice. These stack changes must not be counted as new scope introduced by the API.

## 5. Required implementation-readiness gates

1. **Fund integrity:** Resolve R-01/R-02 first; publish full posting tables and withdrawal outcome handling. Test simultaneous financial operations, rollback, replay, late callbacks, and already-refunded holds.
2. **State and permission decisions:** Settle application multiplicity, deadline handling, pending-review sanctions, start timing, reassignment history, and account gates. Amend the higher-authority artifacts when the chosen rule changes them.
3. **Privacy:** Define KTP retention and reviewer authorization, precise-location access/retention, and reassignment isolation. Test all private representations, not only the main quest DTO.
4. **Usable HTTP contract:** Resolve Admin login, response variants, action enums, pagination, polling, and report resolution. Specify an authoritative schema or equally precise field tables; illustrative ellipses are not an executable schema.
5. **Deferred decisions:** Keep auto-release disabled until approved. Do not solve unresolved funds or cancellation policy by introducing force-release or dispute capabilities.
6. **Final verification:** At the HTTP boundary, run verified and unverified happy paths, rejection/cancellation paths, role denials, moderation flows, pagination, and polling. At the escrow seam, run the financial invariants. Re-review the amended contract against the revised spec/ERD/diagrams.

## 6. Verification evidence and limitations

Executed read-only document checks returned:

- 61 endpoint headings, 61 unique IDs, complete sequence E-01 through E-61.
- 42 unique FR rows in the API traceability table.
- 20 numbered sequence source files available and their behavioral flows reviewed.
- The ledger counterexample yields 10,000 ledger net versus 60,000 total wallet balance; the claimed invariant evaluates false.
- The documented Trust Score example computes to 40.42; its formula's maximum is 43.00.
- API content hash matched the review-start baseline during the numerical/inventory check. The final verification command checks it again alongside this report's existence and finding counts.

These checks verify document structure and specific contradictions, not correctness of a running API. No backend implementation, payment sandbox integration, storage deletion job, or concurrency test suite was available as an executed deliverable in this task. The workspace is not a Git repository, so preservation is checked using the contract hash rather than a Git diff. The specification, ERD, API contract, and diagrams were not edited.

**Review artifact:** `/home/giant/Desktop/project/ITK/IPPL/docs/reviews/QUESTLY-API-CONTRACT-2026-001-review.md`
