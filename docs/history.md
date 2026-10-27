# History

**Owns:** revision history for both the specification and the API contract, the record of every resolved review finding, and the academic references.

> This file is archival. It is safe to skip when building, and it must not be edited to change a rule: a rule lives in `decisions.md`, `lifecycle.md`, or `api-contract.md`. Findings were moved here out of the live contract so that the contract ends at its traceability and values chapters.

---

## 16. Academic References

- Sommerville, I. (2016). *Software Engineering* (10th ed.). Pearson.
- Pressman, R. S., & Maxim, B. R. (2020). *Software Engineering: A Practitioner's Approach* (9th ed.). McGraw-Hill.
- IEEE Std 830-1998: *Recommended Practice for Software Requirements Specifications*.
- IEEE Std 1016-2009: *Standard for Information Technology, Systems Design, Software Design Descriptions*.

---

---

## 17. Revision History

| Version | Date | Changes |
|---|---|---|
| 1.0 | 5 October 2026 | Concept and scope specification. Escrow had the status Deferred in its entirety; verification accepted KTP or KTM |
| 1.1 | 20 October 2026 | The escrow chapter was divided into six subsections with separate statuses; escrow, top-up, commission, refund, and Adventurer cancellation became Locked, while auto-release remained Deferred. KTM was removed because it is not valid for the public segment. Identity boundaries were clarified so they would not conflict with verification |
| 2.0 | 20 October 2026 | The document was merged with PROJECT_CONTEXT.md v3.0 and became the single source of truth. General project information, tech stack, user roles, quest categories, the complete state machine, the use case list, 42 functional requirements, non-functional requirements, the data flow diagram, contributor prohibitions, and academic references were added. The reference to "44 FR" was corrected to 42 FR according to the actual number of items |
| 2.1 | 20 October 2026 | The tech stack was adjusted according to new decisions: Django serves as an API only, the admin was separated into a React application with Vite, object storage moved from Firebase Storage to an S3-compatible service, push notifications use Expo Push Notification Service, and real-time communication uses polling with WebSocket removed from the MVP scope. A subsection explaining the rationale for stack selection was added |
| 2.2 | 20 October 2026 | Decisions from the API contract review were incorporated. account_status and verification_status were separated with explicit precedence rules. The double-entry ledger model and the withdrawal state machine were added to Chapter 5. Multiple applications while Applied and cancellation while Open or Applied were added to Chapter 6. Precise location access and deletion rules were added to Chapter 8.4 and to the privacy NFRs. The obsolete WebSocket scalability requirement was corrected. KTP retention remains an open decision |
| 2.3 | 20 October 2026 | Application outcome vocabulary clarified in Section 5.5: `cancelled_by_giver`, `rejected`, and `withdrawn` are distinct outcomes. Section 8.4 item 5 widened so both participants keep read-only access to location history while a quest is Completed |
| 2.4 | 21 October 2026 | Lecturer decisions incorporated: auto-release is enabled after 24 hours without Quest Giver action on Completed; KTP objects are retained in private storage after verification; each quest has a Quest Giver-defined `start_by` and configurable grace period, with assignment timeout penalizing the Adventurer and reopening or expiring the quest |
| 2.5 | 21 October 2026 | Ban policy locked: banned users retain ledger balances but cannot transact or withdraw; open/applied quests owned by a banned Quest Giver are cancelled and refunded, active Adventurer assignments reopen or expire by deadline, and completed quests remain eligible for confirmation or auto-release |
| 2.6 | 21 October 2026 | Adventurer cancellation is allowed during `In Progress`; before the quest deadline the quest reopens with escrow held, and after the deadline the quest expires with a full refund and no commission |
| 2.7 | 21 October 2026 | MVP XP thresholds locked as configuration levels 1–10 with thresholds 0, 30, 80, 150, 250, 400, 600, 850, 1150, and 1500 |
| 2.8 | 21 October 2026 | Low Trust Score consequence locked: it affects applicant sorting and Quest Giver filtering but does not automatically block browsing, applying, or selection; serious violations use Admin sanctions |
| 2.9 | 21 October 2026 | Sanction policy locked: suspension may carry an automatic expiry while a ban never expires automatically; the Admin who imposed a sanction may not lift it unless they are the only active Admin; lift reasons use a closed enum |
| 2.11 | 25 October 2026 | Assignment start grace locked at two hours, and the missing deadline transition for `Accepted` and `In Progress` added, so a started quest whose Adventurer disappears cannot hold escrow indefinitely. Section 13.1 now carries every numeric limit the contract enforces, and Section 15 now lists delivery work instead of open decisions |
| 2.10 | 21 October 2026 | Fourth review corrections: retention stated as locked with no purge on decision; the full set of post-acceptance exits enumerated; `timed_out` added as an application outcome and to the state diagram; the gamification gaps closed; duplicate decision numbering disambiguated |

---

## API contract history

The sections below were moved out of `api-contract.md`. Review findings belong here, not in the live contract.

---

## 26. Revision History


| Version | Date | Author | Changes |
|---|---|---|---|
| 1.0 | 20 October 2026 | Gian Alharitz Ueldy Secondri | First complete API contract: 24 sections, 61 endpoints (E-01 to E-61), 42 FR traced, cross-cutting transport, authentication, authorization, error, pagination, idempotency, upload, moderation, state-machine, and rate-limit contracts |
| 1.1 | 20 October 2026 | Gian Alharitz Ueldy Secondri | Revised against specification 2.2 and the review of 20 October 2026. Money rewritten as a double-entry ledger with complete posting tables and derived balances; withdrawal state machine, payout callback, and reconciliation added; webhook rewritten around a provider boundary with event identity and late-settlement handling; idempotency persisted as an operation record; verification and sanction state separated; multiple applications, `applied` cancellation, deadline enforcement, reassignment isolation, precise-location authorization, KTP retention policy, idempotent Admin deletion, report resolution, reproducible gamification, a single account gate, per-class moderation, sequence-based polling, and corrected schemas, enums, ordering, and pagination. Endpoints E-62 to E-67 added; endpoints E-01 to E-61 retained unchanged in number. Sections 25 to 27 added. Previous version archived at `docs/archive/QUESTLY-API-CONTRACT-2026-001-v1.0.md` |
| 1.2 | 20 October 2026 | Gian Alharitz Ueldy Secondri | Corrected the contradictions found by the second review (N-01 to N-13) without changing the architecture. `application_status` split into `rejected`, `withdrawn`, `expired`, `cancelled_by_giver`, and `cancelled_by_admin`, with a matching `quest_cancelled` notification. Quest detail restricted to participants once a quest leaves `open`. `conversation_id` added to the chat history read, and the reassignment read path made usable. Location history readable by both participants while `completed` and never writable. Verification approval no longer refuses a sanctioned account. Admin single-user balance totals permitted and bounded. `report_id` optional on message deletion. Bounded pagination and retired-code claims made accurate. Endpoint count corrected to six added. lifecycle.md api-contract.md §5.5 item 3 and requirements.md §8.4 item 5 synced; ERD nullability and enum case corrected |
| 1.3 | 21 October 2026 | Gian Alharitz Ueldy Secondri | Corrections from the third review (V3-01 to V3-04). The approved evidence example now reports `image_moderation`. The ERD withdrawal states are lowercase wire values. E-56 records the `quest_cancelled` notification in the state matrix. The `cancelled_by` payload field is defined as `quest_giver`, `admin`, or `system_expiry`, distinct from the application status |
| 1.4 | 21 October 2026 | Gian Alharitz Ueldy Secondri | Lecturer-approved decisions incorporated: auto-release enabled after 24 hours, KTP objects retained privately after verification, and per-quest `start_by` with configurable grace period and assignment-timeout handling |
| 1.5 | 21 October 2026 | Gian Alharitz Ueldy Secondri | Ban policy incorporated: balances remain in the ledger, banned users cannot transact or withdraw, open/applied Quest Giver quests are cancelled and refunded, active Adventurer assignments reopen or expire by deadline, and completed quests remain eligible for confirmation or auto-release |
| 1.6 | 21 October 2026 | Gian Alharitz Ueldy Secondri | Adventurer cancellation expanded to `in_progress`; before the quest deadline the assignment reopens the quest with escrow held, while after the deadline the quest expires and refunds escrow without commission |
| 1.7 | 21 October 2026 | Gian Alharitz Ueldy Secondri | MVP XP thresholds locked as configuration levels 1–10 with total XP minimums 0, 30, 80, 150, 250, 400, 600, 850, 1150, and 1500 |
| 1.8 | 21 October 2026 | Gian Alharitz Ueldy Secondri | Low Trust Score consequence locked: it affects applicant sorting and Quest Giver filtering but does not automatically block browsing, applying, or selection; serious violations use Admin sanctions |
| 1.11 | 25 October 2026 | Gian Alharitz Ueldy Secondri | Assignment start grace locked at 2 hours and transition **T14** added: a deadline sweep for `accepted` and `in_progress`, closing a path where a started quest whose Adventurer disappeared held escrow indefinitely. The ERD amendment register is closed with D-10 |
| 1.10 | 21 October 2026 | Gian Alharitz Ueldy Secondri | Fourth review corrections: retention, auto-release and the assignment-timeout transition made explicit; `timed_out` application status and `assignment_timed_out` notification added; sanction persistence fields written by E-59 and E-60; XP examples aligned to the locked table; sanction reason vocabulary unified |
| 1.9 | 21 October 2026 | Gian Alharitz Ueldy Secondri | Sanction policy locked: suspension may carry `sanction_expires_at` with automatic expiry, ban never expires automatically, the imposing Admin cannot lift their own sanction unless they are the only active Admin, and lifts use a closed `sanction_reason_code` enum |

---

## 27. Resolved Findings

Every finding in `docs/reviews/QUESTLY-API-CONTRACT-2026-001-review.md` is answered below. "Resolved" means the contract now states the rule the review asked for; "Accepted with rationale" means the review raised an observation rather than a defect, and the contract either embeds the observation or records why the remaining item is an owner decision.

| ID | Severity | Subject | Status | Resolved in |
|---|---|---|---|---|
| R-01 | Critical | Ledger conservation invariant contradicted the hold entries | Resolved | api-contract.md §7 intro, api-contract.md §9.1 (posting table, derived balances, global conservation), E-22, E-36, api-contract.md §12.6 |
| R-02 | Critical | Withdrawal timeout and asynchronous settlement had no safe reconciliation contract | Resolved | api-contract.md §7.5 (state machine, `unknown`, no automatic refund), api-contract.md §8.3 (payout callback), E-65, E-66 |
| R-03 | Major | Top-up webhook acknowledged unresolved settlement and lacked a provider boundary | Resolved | api-contract.md §8.1 (adapter boundary, signed timestamp, currency), api-contract.md §8.2 (event identity, response semantics, late settlement, unknown reference) |
| R-04 | Major | Client idempotency had no persistence or security scope | Resolved | api-contract.md §3.9 (`IDEMPOTENCY_RECORD`, scope, fingerprint, replay, in-progress), E-16, E-18, E-22, api-contract.md §24.1 D-7 |
| R-05 | Major | Verification review could erase suspension or ban state | Resolved | api-contract.md §3.5 (two fields, precedence, ban eligibility, replacement rule), E-09, E-10, E-59, E-60, E-64 |
| R-06 | Major | Multiple-applicant behaviour was internally impossible | Resolved | lifecycle.md §3.14 T2, api-contract.md §10.3 (applied excluded from the Guild), E-26 (apply while `applied`), E-28 (atomic selection) |
| R-07 | Major | Cancellation eligibility and deadline enforcement were underspecified | Resolved | lifecycle.md §3.14 T10/T11, E-25 (`open` or `applied`), E-26 (`expires_at` checked at commit), lifecycle.md §10.6 (deadline applies to `applied`), E-31 (explicit start) |
| R-08 | Major | Reassignment chat isolation contradicted the ERD and itself | Resolved | api-contract.md §14.1 (`assignment_id`, `seq`, `updated_seq`), api-contract.md §14.2 (routing, revocation, read-only policy), E-30, E-67, api-contract.md §24.1 D-1 |
| R-09 | Major | Precise-location access and deletion had unauthorized exceptions | Resolved | api-contract.md §3.4 (every read path, no inference), api-contract.md §10.1 (stable fuzzy area), api-contract.md §10.4 (deletion rule), api-contract.md §12.3, api-contract.md §18.2 (Admin sees fuzzy only), api-contract.md §18.3 |
| R-10 | Major | KTP retention absent and reviewer-only access undefined | Resolved | api-contract.md §5.4 (claim-scoped access), api-contract.md §5.7 (locked retention policy object), E-63, api-contract.md §24.1 D-9 |
| R-11 | Major | Admin quest deletion could refund an already refunded hold | Resolved | api-contract.md §18.3 (allowlist, idempotent repeat, refund conditional on `held`), api-contract.md §9.1 rule 4 |
| R-12 | Major | Forwarded reports could never reach a resolved state | Resolved | api-contract.md §15.1 (`resolution`, `resolved_by`), api-contract.md §15.5 (linkage rule), E-43, E-56, E-59, E-60, api-contract.md §24.1 D-6 |
| R-13 | Major | Gamification outputs were not reproducible | Resolved | api-contract.md §13.2 (inputs, normalisation, recompute triggers), api-contract.md §17.1 (`trust_score_components`, `level_thresholds_configured`), api-contract.md §17.2, api-contract.md §24.3 G-2/G-9 |
| R-14 | Major | No single usable Admin or suspended-user contract | Resolved | api-contract.md §3.3 (refresh exception, Admin principal), api-contract.md §3.5 (sanction overlay), E-02 (user and Admin variants), E-28 (counterparty eligibility), E-60 (`session_policy` removed), E-64 |
| R-15 | Major | Image moderation fallback and upload semantics were not implementable | Resolved | api-contract.md §3.11 (four content classes, upload order, orphan cleanup), api-contract.md §3.13 (per-class moderation, simulation never claims approval), E-34 (`202 pending`), E-40, E-35 |
| R-16 | Major | Polling could lose same-second messages and never propagated moderation | Resolved | api-contract.md §3.10 (`seq`), api-contract.md §3.10.1 (polling contract, updates, tombstones), api-contract.md §14.1, api-contract.md §14.2, E-46, api-contract.md §16.2 (`message_removed` payload) |
| R-17 | Minor | Shared schemas and validation rules contradicted each other | Resolved | api-contract.md §3.6.3 (403/404 by resource class), api-contract.md §3.10 (`ledger_range` on balances), api-contract.md §3.8 (case-insensitive enums), api-contract.md §3.12 (complete enums and audit actions), E-26 (error order), E-34 (duplicate precedence), E-61, api-contract.md §20.8 |
| R-18 | Minor | Sequence-diagram deviations were incomplete or misattributed | Resolved | api-contract.md §24.2 (`message_removed` is an API proposal), api-contract.md §24.4 items 1 and 5, api-contract.md §24.5, api-contract.md §21.3 |
| R-19 | Minor | Registration introduced an unregistered field and an unsafe password boundary | Resolved | E-01 (byte-based password limit, `full_name` proposal), api-contract.md §23 |
| R-20 | Minor | List and filter contracts left ordering and continuation undefined | Resolved | api-contract.md §3.7 (total order, cursor validation, bounded exceptions), api-contract.md §3.8 (ranges, scope-dependent defaults), E-23, E-27, E-52 (`xp_cursor`), E-53 (UTC window, tie-break), E-54, E-57 |
| R-21 | Observation | Deferred auto-release is correctly represented but its consequence is unresolved | Superseded by lecturer decision | Auto-release is now Locked and enabled at 24 hours (api-contract.md §21.1, api-contract.md §10.4, api-contract.md §24.3 G-7). The earlier deferred treatment no longer applies |
| R-22 | Observation | Excluded capabilities remain absent but scope claims need narrower language | Accepted with rationale | api-contract.md §2.2 (force-release limited to accepted work, server-push limited to API transport), api-contract.md §21.3. The narrower wording is adopted; no endpoint family was added |
| R-23 | Observation | ERD amendments are necessary but logical models need not enumerate every DTO field | Accepted with rationale | api-contract.md §24.1 (D-1 to D-9, each with a reason and a proposed resolution), api-contract.md §22.3. Computed DTO fields are documented as projections rather than as entities |

---

---

## 28. Resolved Findings from the Second Review

The second review (`docs/reviews/QUESTLY-API-CONTRACT-2026-001-review-v2.md`) raised thirteen internal contradictions, numbered N-01 to N-13, plus two product decisions that block behaviour. All are answered here. A partial verdict in that report meant the rule existed but a second passage contradicted it; the correction below removes the contradiction rather than restating the rule.

| ID | Severity | Subject | Resolution in version 1.2 |
|---|---|---|---|
| N-01 | Major | E-09 refused a decision on a sanctioned account and also said the approval stands | The `409 INVALID_STATE` row now covers only an already-decided submission. api-contract.md §5.5 side effects are unchanged: the approval stands and `account_status` is never written |
| N-02 | Major | E-58 returned derived totals that api-contract.md §3.3 rule 7 forbade | Rule 7 now permits the two derived totals on a single-user moderation view and continues to forbid any cross-user aggregation. E-58 is named as the only such endpoint |
| N-03 | Major | E-25 sent no notification while api-contract.md §16.2 and lifecycle.md §19 said applicants were notified | `quest_cancelled` added to the enumeration; E-25 step 6, api-contract.md §16.2 and lifecycle.md §19 now agree that every closed applicant is notified |
| N-04 | Major | An `applied` quest was unreadable although api-contract.md §10.3 said it remained reachable | One rule in api-contract.md §3.4: any authenticated account while `open`, participants only afterwards. api-contract.md §10.3 and E-24 now say the same thing |
| N-05 | Major | E-67 read messages through a `conversation_id` that E-39 did not define | `conversation_id` added to E-39 with its authorization rule; closed conversations are readable by the Quest Giver and the status gate applies to the current conversation only |
| N-06 | Minor | An unreachable code sat inside the completeness claim, and two endpoints answered `403` to outsiders | `QUEST_ALREADY_DELETED` moved to a retired-codes note excluded from the check; E-35 and E-39 answer `404` to a caller with no relationship |
| N-07 | Minor | T10 expired only `open` quests | T10 now reads `open` or `applied`, and undecided applications close as `expired` in the same transaction |
| N-08 | Minor | E-46 required `report_id` although api-contract.md §18 declares it optional | `report_id` is optional; without it the message is tombstoned, no report changes, and the `report` block is omitted |
| N-09 | Minor | Pagination shapes did not cover the verification history or the leaderboard | The bounded list now has five entries including E-06, and E-53 is declared as a complete top-`limit` with no continuation |
| N-10 | Minor | Six added endpoints were counted as five | api-contract.md §24.5 and api-contract.md §25 both say six, and api-contract.md §25 explains that E-62 sits in api-contract.md §8.3 |
| N-11 | Minor | E-63 referenced a claim-release path with no contract | The path is removed; a claim is released by decision or by expiry |
| N-12 | Minor | `moderation_engine` had no value for image moderation | `image_moderation` added to the closed enum, with the text and image primaries kept distinct |
| N-13 | Minor | Four broken cross-references and two ERD mismatches | Section references corrected in api-contract.md §1.2, api-contract.md §1.3, api-contract.md §1.4 and api-contract.md §3.4; ERD `object_key` marked nullable after purge and `event_type` values aligned to lowercase |

**Product decisions adopted.**

| ID | Decision | Effect |
|---|---|---|
| PD-1 | Application outcome vocabulary | `rejected` (declined), `withdrawn` (Adventurer left after acceptance), `cancelled_by_giver`, `cancelled_by_admin`, `expired`. Only `withdrawn` counts against the Trust Score; the other closers are neutral |
| PD-2 | Location access while `completed` | Both participants keep read-only access to the recorded history; tracking stays stopped and the rows are deleted at the next terminal transition. requirements.md requirements.md §8.4 item 5 updated to say the same |

The remaining product decisions listed in the second review (PD-3 to PD-8) are values, not behaviours, and stay isolated behind configuration or neutral response fields: KTP retention, auto-release, banned-user balances, XP thresholds, `full_name`, and the payout reconciliation window.

---

## 29. Resolved Findings from the Third Review

The third review (`docs/reviews/QUESTLY-API-CONTRACT-2026-001-review-v3.md`) confirmed N-01 to N-11 and PD-1 and PD-2 as resolved end to end, and found no regression in the ledger or withdrawal model. Four corrections remained.

| ID | Severity | Issue | Resolution in version 1.3 |
|---|---|---|---|
| V3-01 | Major | The approved evidence example in E-34 reported the text engine | The example now reports `image_moderation`, which is the primary for non-identity images (api-contract.md §3.13). `openai_moderation` appears only in text examples |
| V3-02 | Major | ERD withdrawal states were title case while the wire enum is lowercase | The ERD note now lists `requested`, `reserved`, `submitted`, `settled`, `failed`, `unknown` and states that these are the wire values |
| V3-03 | Moderate | E-56 emitted `quest_cancelled` but its state-matrix row listed no notification | The E-56 row now records `quest_cancelled` for applications closed by Admin deletion |
| V3-04 | Minor | T10 labelled an expiry notification `cancelled_by: expired`, which reads like an application cancellation | `cancelled_by` is now defined as `quest_giver`, `admin`, or `system_expiry`; the application status for expiry is `expired`, and the two fields are documented as distinct |

After these edits the document is internally consistent at the level a document review can establish. No service, payment sandbox, or concurrency test has been executed, so behavioural verification remains the job of the implementation and its test seams.

---

## 30. Resolved Findings from the Fourth Review

The fourth review examined version 1.9 against specification 2.9, after nine lecturer-approved decisions were applied in one batch. It found one decision fully consistent (low Trust Score), eight partially implemented, and 23 new issues, of which two were Critical. Version 1.10 resolves all 23.

| ID | Severity | Issue | Resolution in version 1.10 |
|---|---|---|---|
| V4-01 | Critical | api-contract.md §5.7 still described retention as an open decision whose safe default was deletion at decision time, while the locked policy is retention | api-contract.md §5.7 now states the locked policy, defines the full retention object, and says explicitly that no purge runs on a decision. E-09 and E-10 report `document_state: retained` |
| V4-02 | Critical | E-34 returned `auto_release_enabled: false`, and lifecycle.md §10.6 and api-contract.md §21.4 still described auto-release as deferred | The example returns `true` with `auto_release_at`; lifecycle.md §10.6 and api-contract.md §21.4 describe the enabled 24-hour behaviour; ERD invariant 10 is rewritten |
| V4-03 | Major | The assignment-timeout transition existed in prose but had no row in the state table, no worker, no matrix row, and no notification | **T13** is added to lifecycle.md §3.14, the sweep to lifecycle.md §10.6, the row to lifecycle.md §19, and `assignment_timed_out` to api-contract.md §16.2 |
| V4-04 | Major | The cancellation error said an Adventurer cannot cancel once `in_progress`, contradicting E-30 | The catalogue now says the Adventurer may cancel while `accepted` or `in_progress` and that only `completed` and later states are refused |
| V4-05 | Major | The lifecycle.md §19 row for E-30 recorded only `accepted → open` | The row records `accepted`/`in_progress` to `open` or `expired`, with escrow held on reopen and refunded on expiry |
| V4-06 | Major | The escrow posting table attributed refunds to T10, T11, and T12 only, omitting the expired branch of T6 | The refund row and rule 3 include the expired branch of T6 and T13; rule 5 now covers the reopen branch separately |
| V4-07 | Major | E-60 contained two items numbered 4 and left the Adventurer case undefined | The side effects are now one ordered list covering balance retention, blocked withdrawal, cancelled Quest Giver quests, released assignments, and untouched `completed` quests |
| V4-08 | Major | Three XP examples used thresholds that contradict the locked table | E-52 reports 80 XP at level 3 with the next threshold at 150, E-36 reports level 2 at 30 XP, and E-58 reports 150 XP at level 4 |
| V4-09 | Major | api-contract.md §21.4 still showed `next_level_min_xp: null` and `level_thresholds_configured: false` | Both rows now show the configured state and describe a threshold revision as a configuration change |
| V4-10 | Major | E-59 and E-60 did not write `sanctioned_by_id` or `sanction_expires_at`, so the expiry worker and the self-lift guard had no data | E-59 writes both; E-60 writes `sanctioned_by_id` and sets `sanction_expires_at` to null |
| V4-11 | Major | Suspension expiry existed in prose with no worker, matrix row, or notification | The sanction-expiry sweep is added to lifecycle.md §10.6, lifecycle.md §19, and api-contract.md §16.2, emitting `sanction_lifted` with `reason_code: sanction_period_completed` |
| V4-12 | Major | The notification matrix listed `quest_cancelled` emitters incompletely and omitted the timeout notification | The emitter column now lists E-25, E-56, E-60, and the T10 worker, with the `cancelled_by` vocabulary; `assignment_timed_out` is a new row |
| V4-13 | Moderate | The completion-rate input was defined as `status = cancelled`, a value no application can hold | It is defined as `status in (withdrawn, timed_out)` and named identically in api-contract.md §13.2 and E-30 |
| V4-14 | Moderate | The lift request field was `lift_reason_code` while the vocabulary was `sanction_reason_code` | The request field and the error description both use `sanction_reason_code` |
| V4-15 | Moderate | `withdrawn` was described as a cancellation after approval without naming the states | It is described as a cancellation while `accepted` or `in_progress`, and `timed_out` is named as the timeout outcome |
| V4-16 | Moderate | lifecycle.md api-contract.md §5.5 rule 2 said the only post-acceptance exits were completion, auto-release, and sanction | The rule now enumerates all five exits: confirmation or auto-release, Adventurer cancellation, assignment timeout, deadline expiry, and Admin sanction |
| V4-17 | Moderate | The spec privacy NFR still called retention an open decision, and api-contract.md §10.5 and the reliability NFR were stale | Retention is stated as locked with no purge on decision, the gamification gaps are closed, and the reliability NFR describes the enabled worker |
| V4-18 | Moderate | The spec state diagram omitted `applied → expired` and the in-progress cancellation path | The diagram and api-contract.md §6.1 now show `applied → expired`, `accepted → expired`, and cancellation from `in_progress` |
| V4-19 | Minor | Auto-release appeared twice in the decision summary and the cancellation rule three times | The duplicate entries are rewritten as refinements of decisions 7 and 8 rather than restatements |
| V4-20 | Minor | The ERD lacked the retention fields, the sanction timestamp, and the confirmation deadline | `USER_VERIFICATION` gains `decision_status`, `policy`, and `document_state`; `USER` gains `sanctioned_at`; `QUEST` gains `completed_at` and `confirmation_deadline_at`; the purge annotation is removed |
| V4-21 | Minor | Undefined `outcome` field in E-28, a stray backtick, stale version labels, and a quotation of a superseded decision | The field is replaced by an audit reason, the backtick is fixed, the labels read 1.10, and the quotation is removed |
| V4-22 | Minor | Low Trust Score was said to affect Quest Giver filtering, but E-27 exposed only sorting | E-27 accepts `trust_score_min` and `trust_score_max` |
| V4-23 | Minor | Three implementation-reference passages still described superseded rules | The state list includes `accepted → expired`, the Trust Score triggers match api-contract.md §13.2, and the dependency paragraph records that every decision is locked |

Two limits remain, and neither is a document defect. First, `ASSIGNMENT_START_GRACE_HOURS` still has no numeric default, because it was deliberately left to deployment. Second, no endpoint, ledger posting, or concurrency path has been executed; consistency at the document level is what this revision establishes.

---
