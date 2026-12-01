# Questly API Contract Review v3

## Verdict

Changes required.

Version 1.2 resolves the substantive contradictions N-01 through N-11 and most of N-13. The two product decisions requested by the second review are carried through the contract and the specification. However, the correction pass introduced or retained two implementation-relevant inconsistencies: the approved-image example in E-34 reports the text moderation engine, and the ERD still uses title-case withdrawal states while the API contract and specification use lowercase wire values. The state-transition matrix also omits the `quest_cancelled` notification emitted by E-56 even though the endpoint and notification matrix require it. These must be corrected before implementation sign-off.

The Critical financial areas remain sound: the ledger is balanced and derived, and withdrawal reconciliation keeps uncertain funds in clearing without an automatic refund.

## N-01 to N-13 verification

| Finding | Status | Evidence and assessment |
|---|---|---|
| N-01 | Resolved | E-09 now limits `409 INVALID_STATE` to submissions already `approved` or `rejected` (lines 920-927). Its transaction writes `verification_status` only and leaves `account_status` untouched (lines 929-937). Section 3.5 rule 1 independently states that approval of a suspended or banned account stands without lifting the sanction (lines 175-179), and the endpoint explicitly repeats this for both sanctioned states (line 937). |
| N-02 | Resolved | Section 3.3 rule 7 now permits available and held derived totals only in the single-user moderation view and prohibits cross-user aggregation (lines 117-120). E-58 returns exactly those two totals and explains the single-user boundary (lines 3002-3021). No contradiction remains between the rule and the response shape. |
| N-03 | Resolved | The notification vocabulary includes `quest_cancelled` (lines 435-436). E-25 closes pending applications as `cancelled_by_giver` and sends `quest_cancelled` to every affected applicant (lines 1770-1777). The production matrix maps the same notification to E-25 (line 2682), and the state matrix repeats it for E-25 (line 3140). The former `application_rejected`/no-notification conflict is gone. |
| N-04 | Resolved | Section 3.4 states that any authenticated account may read an `open` quest, while only participants may read `applied` and later quests (lines 135-138). E-23 says an `applied` quest is absent from the Guild and returns it only to participants through direct read (line 1685). E-24 returns `404 RESOURCE_NOT_FOUND` to a non-participant once the quest is not `open` (lines 1713-1731). The three passages now describe the same participant-only rule. |
| N-05 | Resolved | E-39 defines optional `conversation_id`, limits closed-conversation selection to the Quest Giver, and says that the current-conversation status gate does not apply to a selected closed conversation (lines 2350-2364). E-67 directs the Quest Giver to this exact path and identifies the same authorization boundary (lines 3728-3752). Assignment ownership and previous-Adventurer revocation are also explicit in E-30 and E-39 (lines 1994-2001 and 2382-2386). |
| N-06 | Resolved | `QUEST_ALREADY_DELETED` is explicitly placed in a retired-code note and excluded from the reachability claim and mechanical check (lines 3166-3168 and 3261-3268). E-35 treats an unrelated caller as `404 RESOURCE_NOT_FOUND` (lines 2157-2185), and E-39 does the same for an outsider to a quest or conversation (lines 2378-2384). |
| N-07 | Resolved | T10 now transitions from `open` or `applied` to `expired` and closes undecided applications in the same transaction (lines 461-481). The scheduled-worker rule repeats both source states and the application closure (lines 1779-1790). The state matrix also records the same transition (lines 3161-3164). |
| N-08 | Resolved | Section 18 makes `report_id` optional for every decision endpoint (lines 2850-2854). E-46 declares it optional and defines the no-report behaviour: tombstone the message, change no report, and omit the response `report` block (lines 2622-2651). |
| N-09 | Resolved | Section 3.7 now lists five bounded arrays, including E-06 verification history, and explicitly declares E-53 as a complete top-`limit` response with no continuation (line 297). E-06 states the ten-entry bound (lines 769-802), while E-53 states the 1-100 limit and absence of `next_cursor`/`has_more` (lines 2805-2838). |
| N-10 | Resolved | Section 24.5 says six identifiers were added and names E-62 through E-67 (lines 3567-3571). Section 25 explicitly says it contains five of the six and explains that E-62 is defined with the webhook contract (lines 3575-3578). |
| N-11 | Resolved | E-63 no longer cites an undefined DELETE endpoint. Its side effects say a claim is released by decision or expiry and that there is no separate release call (lines 3580-3604). The endpoint inventory contains E-63 as a complete section. |
| N-12 | Partially resolved | The closed enum now contains `image_moderation` and Section 3.13 distinguishes text and non-identity image primaries (lines 400-428 and 444-458). The pending E-34 response correctly uses `simulated_image_review` (lines 2118-2133). However, the approved E-34 response still says `"moderation_engine": "openai_moderation"` at line 2110, although this is an image evidence upload and the normative image rule requires `image_moderation`. The correction is incomplete and would cause an incorrect wire value for a real approved image decision. |
| N-13 | Partially resolved | The cross-references in the document control and authorization passages now point to the existing sections and the Section 28 summary identifies the intended corrections (lines 13-47, 122-149, and 3797-3815). The KTP `object_key` is explicitly nullable after purge in the ERD (lines 244-254), and ledger `event_type` values are lowercase in the contract and ERD notes (contract lines 414-420; ERD lines 203-214). However, the ERD still lists `WITHDRAWAL.status` as `Requested`, `Reserved`, `Submitted`, `Settled`, `Failed`, and `Unknown` (ERD line 214), while the contract's closed enum is lowercase `requested`, `reserved`, `submitted`, `settled`, `failed`, `unknown` (contract lines 422-424) and the specification uses the same title-case terms only as prose-state labels. The logical ERD is therefore not aligned with the API wire vocabulary. |

## PD-1 and PD-2 end-to-end verification

### PD-1: application outcome vocabulary

The contract's `application_status` enum is `applied`, `accepted`, `rejected`, `withdrawn`, `expired`, `cancelled_by_giver`, and `cancelled_by_admin` (line 410). The state-producing passages use those values as follows:

- E-28 auto-rejects losing applicants as `rejected` (lines 1917-1924).
- E-29 explicitly sets a rejected application to `rejected` (lines 1931-1960).
- E-25 closes pending applications as `cancelled_by_giver` (line 1772).
- E-30 sets the accepted application to `withdrawn` (lines 1974-2001).
- T10 closes undecided applications as `expired` (lines 1783-1790).
- E-56 closes open applications as `cancelled_by_admin` (lines 2944-2977).

The specification independently names `cancelled_by_giver`, `rejected`, and `withdrawn` as distinct outcomes (Spec lines 344-350), and its revision history records the clarification (Spec line 771). The notification vocabulary and matrix use `quest_cancelled` for quest cancellation rather than misrepresenting it as `application_rejected` (contract lines 435-436 and 2677-2694). PD-1 is therefore resolved end to end.

One wording issue remains: the T10 row in the state matrix describes closed applicants as receiving `quest_cancelled` with `cancelled_by: expired` (line 3162), while the application status itself is `expired`. This is coherent as a notification payload, but the payload schema should explicitly distinguish `cancelled_by` from the application status to prevent clients treating the notification as an application cancellation.

### PD-2: location access while `completed`

The contract grants precise read access to the Quest Giver and current Adventurer through `completed` and explicitly describes that state as read-only history (Section 3.4, lines 136-138). E-33 is readable in `accepted`, `in_progress`, and `completed`; it sets `tracking_active` only for `in_progress`, and E-32 refuses new updates outside `in_progress` (lines 2063-2082). The precise point and update rows are deleted at `paid`, `cancelled`, `expired`, or deletion (lines 481, 1732, and 2061).

Spec §8.4 item 5 now states the same completed-state read-only history rule and that no new updates are recorded (Spec lines 489-496). PD-2 is resolved across the contract and specification. The ERD's broad phrase "deleted after a terminal status" (ERD line 366) is compatible because `completed` is not treated as terminal by the contract; this interpretation should nevertheless be kept explicit in implementation documentation.

## Mechanical checks

The following checks were rerun against the current files.

| Check | Result | Evidence |
|---|---|---|
| Endpoint headings | Pass: 67 headings | The contract contains one heading for each E-01 through E-67. The inventory includes E-62 in §8.3 and E-63 through E-67 in §25. |
| Endpoint identifier uniqueness | Pass | The 67 headings contain unique identifiers; no duplicate heading was found. |
| Endpoint removal | Pass | The revision history states E-01 through E-61 were retained, and the current headings cover E-01 through E-61 plus E-62 through E-67. |
| Error-code catalogue reachability | Pass with explicit retirement | Section 20 states the endpoint/catalogue check and explicitly excludes retired `QUEST_ALREADY_DELETED` (lines 3166-3168 and 3276-3278). No endpoint error table was found to use the retired code. |
| Retired-code handling | Pass | `QUEST_ALREADY_DELETED` is isolated in the retired-code note and is not presented as a live endpoint outcome (line 3268). |
| Internal section references | Pass for the previously broken references | The formerly broken control and authorization references now point to existing sections; the cited Section 28 resolution is reflected at lines 13-47 and 122-149. Specification references are clearly identified as specification references rather than contract sections. |
| Mermaid blocks | Pass structurally | The ERD contains three Mermaid `erDiagram` blocks, each fenced and closed: View 1, View 2, and View 3 (ERD lines 9-97, 109-201, and 219-344). No Mermaid block was added or removed by the v1.2 correction pass. |

## New issues introduced or retained by the correction pass

| ID | Severity | Location | Issue | Required correction |
|---|---|---|---|---|
| V3-01 | Major | E-34, line 2110 | The approved completion-evidence example reports `openai_moderation`, but evidence is a non-identity image and the closed enum assigns image moderation to `image_moderation`. The enum and prose are correct; the example is not. | Change the approved E-34 example to `image_moderation`. Keep `openai_moderation` for text examples only. |
| V3-02 | Major | ERD line 214 versus contract lines 422-424 and §3.10 | The ERD lists withdrawal status values in title case while the API's closed wire enum is lowercase snake case. The Section 28 claim that enum case was aligned is not true for this ERD note. | Change the ERD note to `requested`, `reserved`, `submitted`, `settled`, `failed`, and `unknown`, or explicitly label the title-case words as prose labels and show the wire values. The latter is less desirable because the ERD is used as an implementation reference. |
| V3-03 | Moderate | State matrix line 3154 versus notification matrix line 2682 and E-56 line 2973 | E-56's state-matrix row lists no notification, although E-56 explicitly sends `quest_cancelled` to affected Adventurers and the notification matrix lists E-56 as an emitter. | Add `quest_cancelled` to the E-56 state-matrix row, with recipients described as applications closed by Admin deletion. |
| V3-04 | Minor | State matrix line 3162 and T10 notification payload | T10 closes applications with status `expired` but labels the notification payload `cancelled_by: expired`. The terms are understandable but can be confused by clients with `cancelled_by_giver` or `cancelled_by_admin`. | Document `application_status: expired` and define `cancelled_by: system_expiry` (or omit `cancelled_by` for expiry) in the notification payload schema. |

## Critical-area regression check

### Ledger conservation

No regression found. The contract states that balances are derived from ledger entries and that every journal transaction balances (lines 1085-1105 and 1495-1525). The complete posting table covers top-up, hold, release, refund, reserve, settlement, and reversal (lines 1475-1499). E-36 debits the escrow account and credits the Adventurer and platform commission in one balanced transaction (lines 2218-2228). Admin deletion and cancellation guard refunds on `held → refunded`, preventing a second refund (lines 1770-1777 and 2969-2977). The ERD repeats the no-balance-column and debit/credit invariants (ERD lines 203-214 and 356-364).

### Withdrawal reconciliation

No regression found. E-18 reserves funds before the gateway call, moves them to `WITHDRAWAL_CLEARING`, and keeps an uncertain result in `unknown` without automatic refund (lines 1320-1351). E-62 rejects silent terminal-state contradictions and escalates them (lines 1454-1473). E-65 exposes the reconciliation queue, and E-66 requires provider evidence for terminal outcomes while leaving `still_unknown` in clearing without a ledger entry (lines 3639-3679 and 3681-3726). The state matrix and error catalogue preserve the same `unknown` semantics (lines 3137-3160 and 3208-3220).

## Remaining product decisions

1. KTP retention policy remains an open decision; the current safe default is deletion at verification decision time (contract §5.7 and §21.2).
2. Auto-release remains Deferred and disabled by default. A completed quest can retain held funds and precise history until a later terminal transition (contract §21.1).
3. The disposition of funds and escrow associated with banned users remains open (contract G-6, lines 3544-3545 and E-60 lines 3073-3079).
4. XP thresholds remain unspecified and configuration-backed (contract G-1 and §21.2).
5. The exact policy owner and grounds for lifting a suspension or ban remain open even though E-64 supplies the endpoint (contract G-5 and E-64).
6. The payout reconciliation window and maximum inconclusive attempts remain configurable/proposed rather than product-locked.

## Recommendation

Fix V3-01 through V3-03 before implementation. V3-04 should be resolved in the same edit because it affects notification consumers but does not change the financial or authorization model. After those edits, rerun the endpoint, error-code, cross-reference, enum, and Mermaid checks and issue a final sign-off review.
