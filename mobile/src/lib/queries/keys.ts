/**
 * Every query key the app uses, in one registry.
 *
 * Invalidation matches by prefix, so a key spelled inline at a call site is a
 * cache entry that silently stops refreshing. That is why these live here rather
 * than beside the hooks that use them: the hooks are split by domain, the keys are
 * not.
 */

export const queryKeys = {
  me: ["users", "me"] as const,
  publicProfile: (userId: string) => ["users", "public", userId] as const,
  // Deliberately not `["wallet"]`: invalidation matches by prefix, so a bare
  // `["wallet"]` would also invalidate every top-up and withdrawal query — and
  // since each poll invalidates the balance when it sees a terminal state, that
  // would make every poll trigger the next one, forever.
  wallet: ["wallet", "balance"] as const,
  // Its own key rather than a bare `["wallet"]` for the reason above: the
  // statement is a separate read that must not be pulled by the balance's
  // invalidations unless the ledger actually changed.
  statement: ["wallet", "statement"] as const,
  topUp: (id: string) => ["wallet", "top-ups", id] as const,
  bankAccounts: ["wallet", "bank-accounts"] as const,
  // The payable banks, from the same catalogue the server validates against.
  // Not nested under `bankAccounts`: invalidation matches by prefix, and
  // saving an account must not re-read a catalogue that did not change.
  banks: ["wallet", "banks"] as const,
  withdrawal: (id: string) => ["wallet", "withdrawals", id] as const,
  // One key per side of the same history read: `mine` is what the caller
  // published, `assigned` what they were accepted to do. The scope is in the key
  // because the two lists page independently and must not share a cache entry.
  questHistory: (scope: string) => ["quests", "history", scope] as const,
  quest: (id: string) => ["quests", "detail", id] as const,
  chat: (id: string, assignment?: string) => ["chat", id, assignment ?? "current"] as const,
  // The owner-facing applicant list (E-27). Its own key rather than a field on
  // the quest: the quest carries only a count, and approving or rejecting one
  // applicant invalidates the list without re-reading the quest's map and
  // evidence.
  questApplicants: (id: string) => ["quests", "applicants", id] as const,
  // Its own key rather than a field on the quest: the listing carries metadata
  // and a fresh signed URL per read, and re-reading the quest to refresh a photo
  // would re-fetch the quest too.
  evidence: (questId: string) => ["quests", "evidence", questId] as const,
  // The two directions of a paid quest's ratings, with the window. Its own key
  // because submitting a rating invalidates it without re-reading the quest.
  questRatings: (questId: string) => ["quests", "ratings", questId] as const,
  guild: (latitude: number, longitude: number, category: string | null) =>
    ["quests", "guild", latitude, longitude, category ?? "all"] as const,
  // The inbox and the badge. Two keys rather than one: the list is paged and
  // only refetched on demand, the badge is a one-row poll, and invalidating one
  // must not force the other to re-read a page it already has.
  notificationList: (unreadOnly: boolean) =>
    ["notifications", "list", unreadOnly ? "unread" : "all"] as const,
  notificationBadge: ["notifications", "badge"] as const,
  gamification: ["gamification", "me"] as const,
  verification: ["users", "me", "verification"] as const,
};
