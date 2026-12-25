import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError, request } from "../api";
import { mergeMessages } from "../chat";
import type { ChatMessage, ChatPage, EvidenceDraft } from "../types";
import { queryKeys } from "./keys";

const pollingInterval = 4000;

function page(
  id: string,
  assignment?: string,
  cursor?: string,
  after?: number,
  signal?: AbortSignal,
) {
  return request<ChatPage>(`/quests/${id}/chat/`, {
    params: {
      assignment_id: assignment,
      mark_read: true,
      limit: 50,
      after_seq: after,
      cursor,
    },
    signal,
  });
}

export function useChat(id: string, assignment: string | undefined, focused: boolean) {
  const client = useQueryClient();
  const key = queryKeys.chat(id, assignment);
  const current = () => client.getQueryData<ChatPage>(key);
  const query = useQuery<ChatPage>({
    queryKey: key,
    enabled: focused && Boolean(id),
    gcTime: 0,
    refetchInterval: ({ state: { error } }) => {
      if (!focused || (error instanceof ApiError && [401, 403, 404].includes(error.status))) {
        return false;
      }
      return pollingInterval;
    },
    retry: false,
    queryFn: async ({ signal }): Promise<ChatPage> => {
      const cached = current();
      if (!cached) return page(id, assignment, undefined, undefined, signal);

      // Drain every change page before advancing the watermark. A send result
      // can already be on screen while earlier incoming messages are in transit.
      const pinned = cached.conversation.assignment_id;
      let cursor: string | undefined;
      let batch: ChatPage;
      const changes: ChatMessage[] = [];
      try {
        do {
          batch = await page(id, pinned, cursor, cached.latest_seq, signal);
          changes.push(...batch.results);
          cursor = batch.next_cursor ?? undefined;
        } while (cursor);
      } catch (error) {
        if (error instanceof ApiError && error.code === "POLL_CURSOR_TOO_OLD") {
          return page(id, pinned, undefined, undefined, signal);
        }
        throw error;
      }
      const latest = current() ?? cached;
      return {
        ...latest,
        conversation: batch.conversation,
        latest_seq: batch.latest_seq,
        results: mergeMessages(latest.results, changes, batch.conversation.id),
      };
    },
  });

  const earlier = useMutation({
    mutationFn: (cursor: string) => page(id, current()?.conversation.assignment_id, cursor),
    onSuccess: (older) => {
      client.setQueryData<ChatPage>(key, (old) => {
        if (!old || old.conversation.id !== older.conversation.id) return old;
        return {
          ...old,
          results: mergeMessages(old.results, older.results, old.conversation.id),
          next_cursor: older.next_cursor,
          has_more: older.has_more,
        };
      });
    },
  });
  return { query, earlier };
}

interface Draft {
  body: string;
  clientId: string;
  assignmentId: string;
  photo?: EvidenceDraft;
}

function messageBody({ body, photo, clientId, assignmentId }: Draft) {
  const fields = { body, client_id: clientId, assignment_id: assignmentId };
  if (!photo) return fields;
  const form = new FormData();
  for (const [name, value] of Object.entries(fields)) form.append(name, value);
  form.append("file", photo.file ?? ({
    uri: photo.uri,
    name: photo.name,
    type: photo.type,
  } as unknown as Blob));
  return form;
}

export function useSendMessage(id: string, assignment?: string) {
  const client = useQueryClient();
  const key = queryKeys.chat(id, assignment);
  return useMutation({
    mutationFn: (draft: Draft) =>
      request<ChatMessage>(`/quests/${id}/chat/`, {
        method: "POST",
        body: messageBody(draft),
      }),
    retry: false,
    onSuccess: (message) => {
      client.setQueryData<ChatPage>(key, (old) => old && {
        ...old,
        results: mergeMessages(old.results, [message], old.conversation.id),
      });
    },
    onError: () => void client.invalidateQueries({ queryKey: key }),
  });
}
