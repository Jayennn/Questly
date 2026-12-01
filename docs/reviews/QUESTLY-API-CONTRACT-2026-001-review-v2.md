# Questly API Contract — Second Review (Version 1.1)

**Document reviewed:** `docs/QUESTLY-API-CONTRACT-2026-001.md`, version 1.1 (3,791 lines, 27 sections, 67 endpoints)
**Predecessor:** `docs/archive/QUESTLY-API-CONTRACT-2026-001-v1.0.md` (2,941 lines, 61 endpoints)
**First review:** `docs/reviews/QUESTLY-API-CONTRACT-2026-001-review.md` (findings R-01 to R-23)
**Review date:** 20 October 2026
**Nature:** Document-level re-review. No runtime test, backend, payment sandbox, or storage job was executed or was available. The contract, specification, ERD, and first review were not modified.

---

## 1. Verdict

**Changes required — narrowly scoped.**

The revision is a material improvement and answers the substance of all 23 first-review findings. The two Critical findings are closed properly rather than cosmetically: money is now a balanced double-entry journal with derived balances, a global conservation invariant and database-enforced journal identity (R-01), and an uncertain payout is held in `WITHDRAWAL_CLEARING` as `unknown` until provider evidence or an Admin reconciliation resolves it, with no automatic refund (R-02). Those two areas no longer block implementation, and the privacy, retention, multi-applicant, cancellation and moderation rules are now specified to a level an engineering team can build against.

The revision is not yet sign-off ready because it introduced a small number of internal contradictions, each of which would produce incorrect behaviour if implemented literally. Seven of the first-review findings are only partially resolved, because in each case the corrected rule is contradicted by a second passage in the same document (most consequentially E-09, which tells an implementer to refuse an approval for a suspended account in its error table while its own side effects say the approval must stand). None of these requires redesign. They are text and table corrections:

1. E-09 error table vs E-09 side effects on a suspended or banned account (N-01).
2. §3.3 rule 7 vs E-58 on Admin access to derived balances (N-02).
3. E-25 vs §16.2 and §19 on cancellation notifications (N-03).
4. §3.4 and §10.3 vs E-24 on reading a quest that is no longer `open` (N-04).
5. E-67 vs E-39 on reading a closed conversation (N-05).
6. §3.14 T10 vs §10.6 and §19 on expiry of an `applied` quest (N-07).
7. §3.7 rule 7 vs E-06 and E-53 on pagination exceptions (N-09).
8. §20 and §20.8 vs the retained `QUEST_ALREADY_DELETED` row (N-06).
9. §18 vs E-46 on the optionality of `report_id` (N-08).
10. §25 and §24.5 counting six added endpoints as five (N-10).
11. E-63 referencing an endpoint that has no identifier (N-11).
12. E-35 and E-39 returning `403` to a caller with no relationship to a private resource (N-06b).
13. Four broken internal cross-references (§1.2, §1.3, §1.4, §3.4).
14. `moderation_engine` has no value for image moderation (N-12).

Verdict per area:

| Area | Verdict |
|---|---|
| Financial model (ledger, escrow, top-up, withdrawal) | Ready for implementation |
| Withdrawal and payout reconciliation | Ready for implementation |
| Quest lifecycle, applications, cancellation, deadlines | Ready apart from N-04, N-07 |
| Chat and reassignment isolation | Requires N-05 before the closed-conversation read can be built |
| Verification, sanctions, Admin contract | Requires N-01 and N-02 |
| Privacy (location, KTP) | Retained rules are implementable; one external mismatch with Spec §8.4 item 5 needs a decision (PD-2) |
| Schemas, enums, pagination, error catalogue | Requires N-06, N-08, N-09, N-12 |
| Endpoint inventory and numbering | Complete; two documentation defects (N-10, N-11) |

---

## 2. Method and coverage

The revised contract was read in full, not sampled. It was compared line by line with version 1.0 where the revision claims a change, and checked against `docs/QUESTLY-SPEC-2026-001.md` (version 2.2), `docs/QUESTLY-ERD-DESIGN.md`, and the findings R-01 to R-23.

Mechanical checks executed against the file (read-only):

| Check | Result |
|---|---|
| Endpoint headings and identifiers | 67 headings, 67 unique identifiers, sequence E-01 to E-67 complete, no duplicate |
| Endpoints present in 1.0 but absent in 1.1 | None (61 retained; 6 added: E-62 to E-67) |
| Retro-renamed endpoints | One: E-20 retitled "Receive a gateway callback" to "Receive a top-up callback"; identifier unchanged |
| `E-nn` references with no matching section | None |
| Internal `§` references that resolve to a contract section | All resolve except the five that refer to the specification (`§2.4`, `§4.5`, `§5.2.1`, `§5.2.2`, `§8.10`) |
| Error codes in the catalogue | 68 |
| Codes written by an endpoint but absent from the catalogue | None |
| Codes in the catalogue never emitted anywhere | One: `QUEST_ALREADY_DELETED` (self-declared, see N-06b) |
| Codes mapped to more than one HTTP status | Two, both declared: `INSUFFICIENT_BALANCE`, `LOCATION_TRACKING_INACTIVE` |
| Worked journal (top-up 100,000 → hold 50,000 → release) | Debits equal credits in every row; derived balances sum to zero |
| Commission arithmetic (`P = 50,000`, `P = 33,333`) | `5,000 / 45,000` and `3,333 / 30,000`; parts sum to `P` |
| Trust Score example (`94.00 × 0.6 + 100.00 × 0.4`, `rating_average 4.70`) | `96.40`; `rating_percentage` recomputes to `94.00` from `4.70` |
| Bounded-list declarations in §3.7 | Four declared, five actually relied on (N-09) |

Numeric and inventory checks confirm the document's own claims about its structure. They do not confirm that a service built from it behaves correctly.

---

## 3. Findings R-01 to R-23

Status values: **Resolved** (the required rule is present and not contradicted elsewhere), **Partially resolved** (the rule is present but a second passage contradicts it), **Not resolved**, **Regressed** (previously correct text made worse).

| ID | Severity | Subject | Status | Evidence in version 1.1 |
|---|---|---|---|---|
| R-01 | Critical | Ledger conservation contradicted the hold entries | **Resolved** | §7 (lines 1089–1105) replaces the balance column with `LEDGER_ACCOUNT`/`LEDGER_TRANSACTION`/`LEDGER_ENTRY` and derived balances; §9.1 (1485–1505) gives a complete posting table for top-up, hold, release, refund, reserve, settle, reversal, a `CHECK` on debit/credit equality, journal identity `<event_type>:<reference_type>:<reference_id>`, append-only entries and a zero-sum global invariant across `EXTERNAL_GATEWAY`; worked journal (1509–1521) balances and sums to zero; E-22, E-36, E-25 post through it |
| R-02 | Critical | Withdrawal timeout and asynchronous settlement had no safe reconciliation contract | **Resolved** | §7.5 state table (1311–1318) with `unknown`; rules 1–8 (1322–1329) including reserve-before-call, no automatic refund, 10-second timeout producing `unknown`, and a sandbox-only synchronous variant; §8.3 E-62 payout callback (1454–1473) with contradiction handling; E-65 (3634) and E-66 (3676) reconciliation, `still_unknown` needing no ledger entry and terminal transitions needing provider evidence |
| R-03 | Major | Top-up webhook acknowledged unresolved settlement and lacked a provider boundary | **Resolved** | §8.1 (1377–1383) declares an internal adapter schema, signature over `timestamp + "." + raw_body`, mandatory `currency`, unique `event_id`; §8.2 response table (1423–1433) separates `applied`/`duplicate` from `accepted` = reconciling; late settlement and unknown reference are recorded and queued (1428–1429, 1437–1439) |
| R-04 | Major | Client idempotency had no persistence or security scope | **Resolved** | §3.9 (314–340): `IDEMPOTENCY_RECORD` with `(actor_id, operation, client_key)` unique, request fingerprint, `in_progress`/`completed`, replay only after re-checking authentication and ownership, disjoint provider and ledger identities; E-16 writes the record before the gateway call (1244) |
| R-05 | Major | Verification review could erase suspension or ban state | **Partially resolved** | Rules are correct in §3.5 (153–183: two fields, precedence, ban eligibility including `pending_review`, pending submissions rejected not replaced, rejection to `rejected`), E-05/E-09/E-10 write `verification_status` only (929–937, 961–964), lifting is E-64 (3601). **Contradicted** by E-09's error table, which returns `409 INVALID_STATE` when the account is `suspended` or `banned` (927) while the same section states the approval stands and records `sanction_unchanged: true` (937). See N-01 |
| R-06 | Major | Multiple applicants were impossible under the advertised preconditions | **Resolved** | §3.14 T2 (468) accepts `open` **or** `applied`; §10.3 (1685) states the Guild excludes `applied` while direct read remains; E-26 (1837) supports further applications while `applied`; E-28 (1917–1921) locks the quest and all applications and auto-rejects the rest atomically, with partial unique indexes on `(quest_id, adventurer_id) WHERE status IN ('applied','accepted')` and `(quest_id) WHERE status = 'accepted'` |
| R-07 | Major | Cancellation eligibility and deadline enforcement were underspecified | **Partially resolved** | Cancellation now allows `open` and `applied` (§3.14 T11 line 477; E-25 1766–1776; §24.4 item 7), deadlines are enforced at commit in E-26 (1849, step 7) and in the sweep (§10.6 1785, 1790), and start is explicit (E-31 2030, §24.4 item 1). **Contradicted** by the state-machine reference itself, where T10 transitions only from `open` (476) whereas §10.6 (1785) and §19 (3158) transition `open` or `applied`. See N-07 |
| R-08 | Major | Reassignment chat isolation contradicted the ERD and itself | **Partially resolved** | §14.1 (2325–2346) adds `assignment_id`, `seq`, `updated_seq`; §14.2 (2352) routes one conversation per assignment and revokes the previous Adventurer; E-30 closes the conversation (1997); E-67 lists closed conversations for the giver (3723); D-1 records the cardinality amendment. **Contradicted** by E-67's read path: it instructs the giver to read through E-39 with `conversation_id`, a parameter E-39 does not define, on a quest state E-39 refuses (3745 vs 2356–2361, 2379). See N-05 |
| R-09 | Major | Precise-location access and deletion had unauthorized exceptions | **Resolved** | §3.4 (137, 149) binds every read path to the owner and current Adventurer while `accepted`/`in_progress` and forbids inference through distance, bounding boxes, ordering or timestamps; §10.1 (1597–1599) makes the fuzzy area stable and stored once; E-55 returns fuzzy only (2900, 2911); deletion at terminal transitions specified in §3.14 (481), §10.4 (1732), E-56 step 4 (2970). Residual external mismatch with Spec §8.4 item 5 recorded as PD-2 |
| R-10 | Major | KTP retention absent and reviewer-only access undefined | **Resolved** | §5.7 (970–995) publishes the policy object with `decision_status: pending` and the safe default `delete_on_decision`, purge audit, failed-purge retry, orphan bound; reviewer access requires a claim (E-63, 3575) re-checked with the role in one query (E-08, 896); purged state returns metadata with `document_url: null` (898); D-9 records the persistence |
| R-11 | Major | Admin deletion could refund an already refunded hold | **Resolved** | E-56 allowlist (2940–2949) includes `cancelled` and `expired` with no movement, refund conditional on `held → refunded` inside the transaction (2968), idempotent repeat returning `idempotent_replay: true` (2963); §9.1 rule 4 (1500) states the same guard; T12 (478) records it |
| R-12 | Major | Forwarded reports could never reach a resolved state | **Resolved** | §15.1 adds `resolution`, `resolved_by`, `linked_moderation_actions` (2454); §15.5 linkage rule (2590–2595) with target-mismatch refusal and no silent bulk closure; `report_id` accepted by E-56 (2926), E-59 (3028), E-60 (3055) and written to `MODERATION_ACTION`; E-46 resolves a message report (2629, 2646) |
| R-13 | Major | Gamification outputs were not reproducible | **Resolved** | §13.2 (2285–2294) defines inputs, normalisation, rounding and zero-denominator behaviour; recompute triggers stated exhaustively in §17.1 (2795), including `paid` without a rating; E-52 exposes `trust_score_components` and `level_thresholds_configured` (2773–2793); examples now recompute (`4.70 → 94.00 → 96.40`); completion rate is a percentage everywhere |
| R-14 | Major | No single usable Admin or suspended-user contract | **Partially resolved** | Refresh-body exception (116), Admin login variant (620–634), suspended login allowed and withdrawal refused (645), `session_policy` removed (3067), counterparty eligibility at approval (1915, 1927), E-64 lift (3601). **Contradicted** by E-58 returning a third party's derived `wallet` totals (3010) against §3.3 rule 7, which forbids any Admin endpoint aggregating a third party's ledger into a balance (119). See N-02 |
| R-15 | Major | Image moderation fallback and upload semantics were not implementable | **Resolved** | §3.11 (375–398) declares four content classes, upload order, orphan compensation; §3.13 (446–459) moderates text and images differently and forbids a simulation from reporting approval; E-34 returns `202 pending` with a retry (2116–2131); E-40 keeps a pending attachment to its sender (2404); `moderation_engine` visibility restricted (458). Enumeration gap recorded as N-12 |
| R-16 | Major | Polling could lose same-second messages and never propagated moderation | **Resolved** | §3.10 adds `seq`; §3.10.1 (363–371) defines `after_seq`, `latest_seq`, tombstones with `updated_seq`, backfill limit, and demotes `since` to inclusive compatibility; §14.1/§14.2 define message `seq`/`updated_seq` and `is_read_only`; E-46 notifies both participants with the watermark keys (2648); §16.2 types the payload (2687) |
| R-17 | Minor | Shared schemas and validation rules contradicted each other | **Partially resolved** | `withdrawal_reversal` present in §3.12 (416) and E-15 (1151); `report_forwarded` and `session.refresh_replay` in the catalogues (438, 440); `ledger_range` on every balance (561, 1105, 1121); case-insensitive enums (304); 403/404 by resource class (253–254); E-26 fixed error order (1841–1853); E-34 duplicate precedence (2138); header table rebuilt (93). **Still open:** §20 (3164) and §20.8 (3273) assert every catalogue code is reachable, but `QUEST_ALREADY_DELETED` is retained and never emitted (3260); and the resource-class rule is not applied in E-35 (2181) or E-39 (2379). See N-06 |
| R-18 | Minor | Sequence-diagram deviations were incomplete or misattributed | **Partially resolved** | §24.2 attributes `message_removed` to the API, not SD-018 (3527); §24.4 item 1 records explicit start as a deviation from Spec §6.1 (3551); §24.5 and §21.3 narrow the absence claims; the automatic-start misattribution is gone (2030). **Still open:** two wire deviations remain unrecorded — E-04 returns `204` where SD-003 documents `200` (694), and E-28/E-29 take `application_id` where SD-010 sends the Adventurer identifier (1894, 1939). Neither appears in §24.1 or §24.4 |
| R-19 | Minor | Registration introduced an unregistered field and an unsafe password boundary | **Resolved** | E-01 checks 72 **UTF-8 bytes** and rejects rather than truncates (518, 525); `full_name` marked a deliberate proposal and recorded in §23 (526, 3475); identifiers treated as sensitive (528); E-02 reuses the same boundary (592) |
| R-20 | Minor | List and filter contracts left ordering and continuation undefined | **Partially resolved** | §3.7 defines total order, tie-breaks, cursor validation, `CURSOR_FILTER_MISMATCH` and `CURSOR_TTL_HOURS` (289–298); §3.8 defines ranges, case handling, `sort=distance` scoping (302–307); E-27, E-52 (`xp_cursor`), E-53 (UTC window and tie-break), E-54, E-57 all document domains and defaults. **Still open:** §3.7 rule 7 declares exactly four bounded arrays (297) while E-06 already relies on a fifth (802), and E-53's response is neither of the two declared shapes (2813–2823). See N-09 |
| R-21 | Observation | Deferred auto-release is correctly represented but its consequence is unresolved | **Accepted with rationale** | §21.1 (3279–3292) keeps `AUTO_RELEASE_ENABLED` false, declares no HTTP trigger, reuses the E-36 service path and states the indefinite-`completed` consequence; §10.4 and §24.3 G-7 record the location-retention cost. Correctly left as an owner decision |
| R-22 | Observation | Excluded capabilities remain absent but scope claims need narrower language | **Accepted with rationale** | §2.2 (62, 67) narrows force-release to accepted work and server-push to API transport, explicitly permitting Expo Push; §21.3 (3332, 3337) restates both; no endpoint family added |
| R-23 | Observation | ERD amendments are necessary but logical models need not enumerate every DTO field | **Accepted with rationale** | §24.1 (3506–3516) lists D-1 to D-9 with reason and proposed resolution; §22.3 (3460–3462) marks the three new entities as amendments and computed fields as projections. One nullability detail is missing (N-13b) |

**Totals:** 13 Resolved, 7 Partially resolved, 0 Not resolved, 0 Regressed, 3 Accepted with rationale.

No finding regressed relative to version 1.0, and no endpoint was silently deleted. The partial verdicts are not residual gaps from the first review; they are contradictions introduced *by* the revision, in passages that were written to answer the finding.

---

## 4. Consistency of the six locked decisions across all endpoints

The six decisions are implemented in the sections that introduce them. Checking them across every endpoint that touches them produces the following.

| Decision | Consistency |
|---|---|
| Double-entry ledger, derived balances | Consistent. No `WALLET_TRANSACTION` or balance column survives (§7, D-3). Every money-moving endpoint names its journal row: E-20 `top_up`, E-22 `escrow_hold`, E-36 `escrow_release`, E-25/§10.6/E-56 `escrow_refund`, E-18 `withdrawal_reserve`, E-62/E-66 `withdrawal_settle` or `withdrawal_reversal`. Every balance-bearing response carries `ledger_range` (E-01, E-14, E-18, E-22, E-25, E-36). Single exception: E-58 reports derived totals to an Admin, contradicting §3.3 rule 7 (N-02) |
| Withdrawal `unknown`, no automatic refund | Consistent across E-18 (state table, rules 1–8), E-19 (`reconciliation` block), E-62 (callback, including provider-contradiction escalation), E-65/E-66 (queue and evidence-bound resolution), §21.4, ERD invariant 7. `unknown` blocks a second withdrawal (rule 6) and is excluded from `total_balance` but shown as `clearing_balance` (1135) |
| Multiple applications while `applied` | Consistent across T2, E-23, E-26, E-27, E-28, E-29, E-25 (closing pending applications on cancellation) and §19. One residual: §3.12 maps the quest-giver cancellation outcome to `rejected` while Spec §5.5 item 3 names the outcome "Cancelled by Quest Giver" (PD-1) |
| Cancellation eligibility | Consistent: giver `open`/`applied` (T11, E-25), Adventurer `accepted` only (T6, E-30), Admin deletion `open`/`applied`/`cancelled`/`expired` (T12, E-56). Contract and spec agree on all three |
| Verification and account status separated | Consistent in §3.5, E-01, E-05, E-06, E-09, E-10, E-59, E-60, E-64 and the login variants. One endpoint-local contradiction: E-09's error row (N-01) |
| Precise location access and deletion | Consistent across §3.4, §10.1, E-21, E-23, E-24, E-32, E-33, E-35, E-55, E-56, §3.14 terminal effects: no Admin path, no inference by distance or ordering, stable fuzzy area, deletion at terminal status. One mismatch with a higher source: Spec §8.4 item 5 grants the Adventurer read access to their own history while `completed`, and the contract has no read path in that state (PD-2) |

---

## 5. New issues introduced by the revision

Each issue is a contradiction between two passages of version 1.1. None is a redesign.

### N-01 — Major: E-09 refuses approval for a suspended or banned account, and also says the approval stands

**Location:** E-09, line 927 (error table) against lines 929–937 (side effects and prose); §3.5 rule 1, line 177.

The error table lists `409 INVALID_STATE` for "Submission already `approved` or `rejected`; or the account is `suspended` or `banned` and the decision would imply an un-suspension". The side effects and the following paragraph state the opposite: the transaction writes `verification_status` only, `account_status` is never read into the write, and for a suspended or banned account "the approval stands", the response reports the actual `account_status` and `sanction_unchanged: true`.

**Impact:** An implementer following the error table returns `409` and never records the identity decision, leaving a suspended account permanently unverified after its document was reviewed and approved. Following the side effects produces the intended behaviour. Two normative passages, one outcome.

**Required correction:** Delete the suspended/banned clause from the `409` row in E-09, leaving `409` for an already-decided submission only. If a decision on a sanctioned account should be refused at all, that is a different product rule and both passages must say so.

### N-02 — Major: E-58 returns an Admin a derived wallet balance that §3.3 forbids

**Location:** §3.3 rule 7, line 119 against E-58, lines 3010 and 3017.

§3.3 states that "no Admin endpoint aggregates a third party's ledger into a balance" and that the only ledger values an Admin sees are individual transaction amounts and escrow records needed for moderation. E-58 returns `"wallet": { "available_balance": 120000, "held_balance": 0 }`, and its own note concedes that these are "the two derived totals".

**Impact:** The two rules cannot both be implemented. The weaker reading (amounts per transaction) is also the one that makes the privacy boundary auditable; the stronger one has already been written into the response shape, so a client will depend on it.

**Required correction:** Choose one. Either amend §3.3 rule 7 to permit the two derived totals on the single-user moderation view (with a justification: a refund decision needs to know that money exists), or remove `wallet` from E-58. Whichever is chosen, the other passage must be edited in the same commit.

### N-03 — Major: E-25 says no notification is sent; §16.2 and §19 say applicants are notified

**Location:** E-25 side effect 6, line 1777 against §16.2, line 2678, and §19, line 3136.

E-25 states: "Notification `quest_reopened` is **not** sent... No other notification is sent, because closing applications is the expected consequence of a cancellation the applicants can see in their own list." The notification production matrix lists `application_rejected` as emitted by "E-28 (auto-reject others), E-29, **E-25 cancellation**", and §19's state matrix repeats it for E-25.

**Impact:** Notification volume and the applicants' experience differ by a factor of N per cancellation. The notification matrix is the artefact a backend uses to enumerate emission points, so this is not a stylistic discrepancy.

**Required correction:** Decide the rule and apply it to all three places. The justification in E-25 is coherent and would make the matrix and §19 wrong; the alternative is equally defensible. This is a small product decision, not a defect in the ledger or lifecycle.

### N-04 — Major: a quest that is `applied` cannot be read directly, although §10.3 says it can

**Location:** §3.4, line 136; §10.3, line 1685; E-24 error table, line 1730.

§3.4 declares quest detail readable by "any authenticated account". §10.3 removes `applied` quests from the Guild and then says the quest "remains reachable by direct E-24 read". E-24 returns `404 RESOURCE_NOT_FOUND` when the quest is "not `open` and the caller is not a participant" — which is exactly the `applied` state for a non-participant, and also the `accepted`, `in_progress`, `completed` and `paid` states.

**Impact:** The multi-applicant rule is buildable, but the three statements describe three different visibility models. A client that shows "this quest is no longer accepting applications" after following a deep link cannot be written against a 404 that is indistinguishable from a deleted quest.

**Required correction:** State one visibility rule for quest detail, then align §3.4, §10.3 and E-24. If the intent is that `applied` and later states are participant-only, say so in §3.4 and delete the "remains reachable" sentence; if the intent is that a non-participant may read a non-open quest with reduced fields, E-24 must return `200` with a restricted projection.

### N-05 — Major: E-67's message read path does not exist in E-39

**Location:** E-67, line 3745; E-39 query parameters, lines 2356–2361; E-39 errors, lines 2377–2381; §3.4, line 142.

E-67 states that messages of a closed conversation are read through `GET /api/quests/{id}/chat?conversation_id=…` and that only the Quest Giver may pass a closed `conversation_id`. E-39 defines no `conversation_id` parameter — its routing is fixed to "the one belonging to the current accepted assignment" (2352) — and its error table returns `403 CHAT_NOT_AVAILABLE` when the quest "has not reached `accepted`, has been cancelled or expired". After a reassignment, the quest is `open`, so the documented read is refused by the resource it is supposed to use.

**Impact:** The reassignment-isolation requirement (Spec §5.4 item 2, R-08) is only half buildable: E-67 can list closed conversations but the giver cannot open one, which is the only reason E-67 exists. A developer would have to invent the parameter and its authorization rule, which is exactly what the contract is meant to prevent.

**Required correction:** Add `conversation_id` to E-39 with its authorization rule (Quest Giver only, closed conversations limited to the giver), and state that the status gate applies to the current conversation and not to a closed one. Alternatively, give E-67 its own message-read response and say so.

### N-06 — Minor: the catalogue-completeness claim is contradicted by a retained code, and the private-resource rule is not applied in two endpoints

**Location:** §20, line 3164; §20.8, line 3273; `QUEST_ALREADY_DELETED`, line 3260; §3.6.3, line 254; E-35, line 2181; E-39, line 2379.

(a) §20 states that "every code here is reachable from at least one endpoint", and §20.8 claims a mechanical check of the same property, but `QUEST_ALREADY_DELETED` is retained with the note that it "is no longer emitted".

(b) §3.6.3 places evidence and chat in the **private** resource class, which answers `404` to a caller with no relationship, and adds that "the endpoint tables below list one of the two and never both for the same condition". E-35 lists `403 FORBIDDEN_RESOURCE` for a non-participant on evidence, and E-39 folds "the caller is not the current assignment's participant" into `403 CHAT_NOT_AVAILABLE`.

**Impact:** (a) is a documentation defect that will fail the document's own stated check, undermining the credibility of the check rather than the API. (b) is behavioural: an outsider probing evidence or chat identifiers learns that the resource exists, which is the enumeration the rule was written to prevent.

**Required correction:** Remove `QUEST_ALREADY_DELETED` from the catalogue or move it to a clearly marked "retired codes" note outside the reachability claim. In E-35 and E-39, return `404 RESOURCE_NOT_FOUND` for a caller with no relationship and keep `403` for a participant in the wrong state.

### N-07 — Minor: the state-machine reference expires only `open` quests

**Location:** §3.14 T10, line 476; §10.6, line 1785; §19, line 3158; §24.4 item 5, line 3555; §24.3 G-8, line 3542.

§3.14 introduces the table as the exhaustive set of transitions ("Every state change in this document is one of the transitions below"), and its T10 row reads "From `open`". §10.6, §19, §24.4 and G-8 all state that an `applied` quest also expires when its deadline passes.

**Impact:** An implementation generated from the transition table would leave `applied` quests with undecided applications in place indefinitely, holding escrow with no path to expiry — the precise failure the deadline decision was added to close.

**Required correction:** Change the T10 row to `open` **or** `applied`.

### N-08 — Minor: E-46 makes `report_id` mandatory where §18 says it is optional

**Location:** §18, line 2850; E-46, line 2629.

§18 states that "every decision endpoint accepts an optional `report_id`" and that `MODERATION_ACTION.report_id` is nullable for that reason. E-46 declares `report_id` **Required**, which also removes the ability for an Admin to delete a message they found while reading a conversation that nobody reported. E-56, E-59 and E-60 correctly treat it as optional.

**Required correction:** Make `report_id` optional on E-46 and state what happens when it is absent (message tombstoned, no report resolved).

### N-09 — Minor: pagination shapes do not cover two real endpoints

**Location:** §3.7 rule 7, line 297; E-06, line 802; E-53, lines 2807–2823.

§3.7 states that all list endpoints use one of two shapes and that exactly four arrays are returned in full as bounded exceptions. E-06 relies on a fifth bounded exception (`history`, 10 entries) and labels it "a documented pagination exception, §3.7 rule 7", which lists four. E-53's leaderboard returns a bare `results` array with `limit` and neither envelope nor `has_more`; it is not one of the two shapes and is not declared as a bounded exception.

**Impact:** Low, but a client generator cannot derive E-53's continuation behaviour, and the count "four" is now false, which weakens the one paragraph that makes the exception list auditable.

**Required correction:** Update the count and add the verification history to the bounded list; declare the leaderboard either as a third bounded shape with an explicit bound (`limit` maximum 100 and no continuation) or return it in the cursor envelope.

### N-10 — Minor: the revision counts six new endpoints as five

**Location:** §24.5, line 3566; §25, line 3573; §26, line 3757.

§24.5 says "The five added identifiers are E-62, E-63, E-64, E-65 and E-66, and E-67" — six items for a count of five. §25 opens with "Five endpoints are added" and contains five (E-63 to E-67), but E-62 is added in §8.3. §26 correctly says E-62 to E-67.

**Required correction:** Say six in both places, and note in §25 that it holds five of the six because E-62 sits with the webhook contract (§1.4 already explains the placement).

### N-11 — Minor: E-63 relies on an endpoint that has no identifier or section

**Location:** E-63 side effects, line 3599.

A claim is released "when the Admin releases it with `DELETE /api/admin/verifications/{id}/claim`". No such endpoint is defined, it has no `E-nn`, and it appears in neither §19 nor §22. The document elsewhere asserts a complete inventory of 67 identifiers.

**Required correction:** Either define the release operation (as part of E-63's response contract, or as E-68 with a full section), or state that a claim is released only by decision or expiry and delete the reference. Leaving a callable HTTP path in a normative sentence without a contract is worse than either option.

### N-12 — Minor: `moderation_engine` cannot report image moderation

**Location:** §3.12, line 428; §3.13, line 452; E-34, line 2108.

The closed enum is `openai_moderation`, `keyword_fallback`, `simulated_image_review`. §3.13 names `IMAGE_MODERATION` (multimodal, on the decoded image) as the primary engine for non-identity images and `KEYWORD_FALLBACK` as the text fallback. E-34 therefore reports an approved image as having been judged by `openai_moderation`, which is the text primary's name, and no value distinguishes a real image decision from a text one.

**Required correction:** Add `image_moderation` to the enum and use it in E-34's `201` example, or rename the enum so that the text and image primaries are distinguishable. Since the enum is declared closed, this is a wire-breaking omission rather than a naming preference.

### N-13 — Minor: documentation and cross-reference defects

**Location and observation:**

(a) §1.2 (line 27) and §1.3 (line 39) state that the review findings are "resolved in Section 26". Section 26 is the revision history; the resolved-findings table is Section 27.

(b) §1.4 (line 47) tells the reader to "use Section 19 or Section 22" to find an endpoint. Section 19 is the state-transition matrix and lists 33 endpoints as deliberately absent from it (line 3160); only Section 22 is a full inventory.

(c) §3.4 (line 138) justifies the stable fuzzy area with "§3.10.1", which is the polling contract. The rule is in §10.1 (line 1598).

(d) ERD alignment: §5.7 rule 1 sets `USER_VERIFICATION.object_key = null` on purge (line 989), but the ERD declares `object_key` as a plain field (ERD line 248) and D-9 records only `document_state` and `purged_at` (line 3516); `object_key` must become nullable. ERD View 2 lists `event_type` values in upper case (`TOP_UP`, `ESCROW_HOLD`, ...; ERD line 209) while §3.12 and E-15 define lowercase wire values and cite the ERD as their source.

None of these changes behaviour. They matter because the document's authority rests on its references resolving; three of the four were introduced in this revision.

---

## 6. Product decisions still required

These are decisions the contract cannot make, either because the specification defers them or because two defensible readings exist. They are listed separately from the defects above.

| # | Decision | Why it cannot be resolved by the contract | Current state in 1.1 |
|---|---|---|---|
| PD-1 | Outcome vocabulary for a quest cancelled by the giver: Spec §5.5 item 3 names the application outcome "Cancelled by Quest Giver"; the contract sets `application_status = rejected` and reserves `cancelled` for an Adventurer's post-approval cancellation | Two distinct product events currently share one status value, or one event is renamed | §3.12 line 410, E-25 step 1 line 1772 |
| PD-2 | Location visibility while a quest is `completed`: Spec §8.4 item 5 grants the accepted Adventurer read access to their own submitted history while `completed`; the contract retains the point until a terminal transition but exposes no read path in that state | The contract's retention rationale and the specification's access rule point in opposite directions | §10.4 line 1732, E-33 line 2087, Spec line 495 |
| PD-3 | KTP retention period | Spec §13.1 item 17 leaves it undecided | `decision_status: pending`, safe default `delete_on_decision`, 7-day pending escalation (§5.7) |
| PD-4 | Auto-release remains Deferred | Spec §5.1/§5.6/§13, IMPL out-of-scope | Disabled by default, no HTTP trigger; indefinite `completed` and retained coordinates acknowledged in §21.1 and G-7 |
| PD-5 | Disposition of a banned user's balance and the escrow held on their quests | No specification rule exists | Money is left in place, quests are left open (G-6) |
| PD-6 | XP thresholds per level | Spec §10.5 gap 1 | `null` and `level_thresholds_configured: false` until a table exists (G-1) |
| PD-7 | `full_name` required at registration | FR-001 and SD-001 do not include it | Required, recorded as a proposal in §23 |
| PD-8 | Payout reconciliation window and attempt ceiling (72 hours, 5 inconclusive attempts) | No specification value | Proposed in §21.2, enforced by E-66 |

PD-1 and PD-2 are the only two that block an endpoint's behaviour. The other six are values or policy that the contract has already isolated behind configuration or a neutral response field, which is the correct treatment.

---

## 7. Verification evidence and limitations

Executed read-only checks on the reviewed file:

- 67 endpoint headings, 67 unique identifiers, complete sequence E-01 to E-67, no duplicates, no gaps.
- 61 of 61 version 1.0 identifiers retained; six added (E-62 to E-67); one title changed without an identifier change.
- No `E-nn` reference resolves to a missing endpoint.
- Every internal `§` reference resolves to an existing contract section except five that address the specification.
- 68 error codes in the catalogue; no code written by an endpoint is missing from it; one catalogue code is never emitted (N-06).
- The worked journal balances row by row and the derived balances sum to zero; commission and net recompute for both the round and odd amounts; the Trust Score example recomputes to the printed value.

Limitations, stated plainly: this is a document review. No service, payment sandbox, storage purge job, notification dispatcher, or concurrency test was executed, and none was available as a deliverable. The sequence diagrams were not re-read in this pass; deviations from them were checked against the contract's own deviation register, which is what R-18 requires. The ERD was compared for entity names, cardinality and field-level claims only. The workspace is not a Git repository, so document preservation was confirmed by not writing to the contract, spec, ERD or first review rather than by a diff.

**Review artifact:** `/home/giant/Desktop/project/ITK/IPPL/docs/reviews/QUESTLY-API-CONTRACT-2026-001-review-v2.md`
