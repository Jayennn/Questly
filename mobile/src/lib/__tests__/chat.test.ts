import { expect, it } from "@jest/globals";

import { chatAssignment, mergeMessages } from "@/lib/chat";
import { notificationTarget } from "@/lib/notifications";
import type { ChatMessage, Quest } from "@/lib/types";

const quest: Parameters<typeof chatAssignment>[0] = {
  status: "accepted",
  my_role: "quest_giver",
  my_application: null,
  assigned_applicant: {
    application_id: "accepted-id",
    id: "runner",
    username: "Ali",
    level: 3,
    trust_score: "88",
    is_verified: true,
    message: "",
    accepted_at: null,
  },
};

it("only opens a thread for the giver and their accepted applicant", () => {
  expect(chatAssignment(quest)).toBe("accepted-id");
  expect(chatAssignment({ ...quest, assigned_applicant: null })).toBeUndefined();
  expect(chatAssignment({ ...quest, status: "applied" })).toBeUndefined();
  const runner: Pick<Quest, "my_application" | "my_role"> = {
    my_role: "accepted_adventurer",
    my_application: { id: "accepted-id", status: "accepted", applied_at: "" },
  };
  expect(chatAssignment({ ...quest, ...runner, status: "in_progress" })).toBe("accepted-id");
  expect(chatAssignment({ ...quest, ...runner, my_role: "viewer" })).toBeUndefined();
  expect(chatAssignment({
    ...quest,
    my_role: "applicant",
    my_application: { id: "other", status: "pending", applied_at: "" },
  })).toBeUndefined();
  for (const status of ["completed", "paid"] as const) {
    expect(chatAssignment({
      ...quest, ...runner, status, my_role: "applicant", assigned_applicant: null,
    })).toBe("accepted-id");
  }
});

function message(seq: number, overrides: Partial<ChatMessage> = {}): ChatMessage {
  return {
    id: String(seq),
    conversation_id: "thread",
    assignment_id: "accepted-id",
    sender: { id: "runner", full_name: "Ali", photo_url: null },
    seq,
    updated_seq: seq,
    body: "Hi!",
    attachment: null,
    moderation_status: "approved",
    sent_at: "2026-01-03T01:00:00Z",
    read_at: null,
    deleted_at: null,
    ...overrides,
  };
}

it("merges older pages, overlapping sends and read receipts in send order", () => {
  const read = message(1, { read_at: "2026-01-03T01:01:00Z", updated_seq: 4 });
  const result = mergeMessages([message(2), message(3)], [read, message(2)], "thread");
  expect(result).toEqual([read, message(2), message(3)]);
  expect(mergeMessages(result, [message(1)], "thread")).toEqual(result);
});

it("keeps tombstones on late responses and discards messages from past assignments", () => {
  const removed = message(1, { body: "", updated_seq: 2, deleted_at: "2026-01-03T01:02:00Z" });
  const old = message(3, { conversation_id: "closed" });
  expect(mergeMessages([removed, old], [message(1)], "thread")).toEqual([removed]);
});

it("opens chat directly for message notifications", () => {
  for (const type of ["new_message", "message_removed"] as const) {
    expect(notificationTarget({ type, payload: { quest_id: "q", assignment_id: "original" } })).toEqual({
      pathname: "/quest/[id]/chat", params: { id: "q", assignment: "original" },
    });
    expect(notificationTarget({ type, payload: { quest_id: "q" } })).toEqual({
      pathname: "/quest/[id]/chat", params: { id: "q" },
    });
    expect(notificationTarget({ type, payload: {} })).toBeNull();
  }
});
