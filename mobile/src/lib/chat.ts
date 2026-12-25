import type { ChatMessage, Quest } from "./types";

export const CHAT_MAX_LENGTH = 1000;

export function chatAssignment(
  quest: Pick<Quest, "status" | "my_role" | "my_application" | "assigned_applicant">,
): string | undefined {
  if (!["accepted", "in_progress", "completed", "paid"].includes(quest.status)) {
    return undefined;
  }
  if (quest.my_role === "quest_giver") return quest.assigned_applicant?.application_id;
  if (quest.my_role === "viewer") return undefined;
  // After completion the API still reports the accepted application, but
  // no longer assigns the precise-location role to its owner.
  return quest.my_application?.status === "accepted" ? quest.my_application.id : undefined;
}

// A receipt or tombstone can arrive while a send or an older page is in flight.
// Replace by ID and version, never by arrival order or timestamp.
export function mergeMessages(
  current: ChatMessage[],
  incoming: ChatMessage[],
  conversationId: string,
): ChatMessage[] {
  const rows = new Map<string, ChatMessage>();
  for (const message of [...current, ...incoming]) {
    if (message.conversation_id !== conversationId) continue;
    const previous = rows.get(message.id);
    if (!previous || previous.updated_seq <= message.updated_seq) {
      rows.set(message.id, message);
    }
  }
  return Array.from(rows.values()).sort((a, b) => a.seq - b.seq);
}

export function chatTimestamp(value: string) {
  const date = new Date(value);
  const time = date.toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" });
  if (date.toDateString() === new Date().toDateString()) return time;
  return date.toLocaleDateString("id-ID", { day: "numeric", month: "short" }) + " · " + time;
}
