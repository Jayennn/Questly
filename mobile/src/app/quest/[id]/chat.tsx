import { Ionicons } from "@expo/vector-icons";
import { router, useIsFocused, useLocalSearchParams } from "expo-router";
import { useMemo, useRef } from "react";
import { ActivityIndicator, FlatList } from "react-native";

import { ChatBubble } from "@/components/chat-bubble";
import { ChatComposer } from "@/components/chat-composer";
import { AppHeader, Screen, StatusBlock } from "@/components/layout";
import { HStack } from "@/components/ui/hstack";
import { StyledImage } from "@/components/ui/interop";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { ApiError } from "@/lib/api";
import { goBackOrReplace } from "@/lib/navigation";
import { useChat } from "@/lib/queries";
import type { ChatMessage } from "@/lib/types";

export default function ChatScreen() {
  const { id, assignment } = useLocalSearchParams<{ id: string; assignment?: string }>();
  const { query, earlier } = useChat(id, assignment, useIsFocused());
  const list = useRef<FlatList<ChatMessage>>(null);
  const back = () => goBackOrReplace(router, `/quest/${id}`);
  const rows = useMemo(() => query.data?.results.slice().reverse() ?? [], [query.data]);
  const denied = query.error instanceof ApiError && [401, 403, 404].includes(query.error.status);

  if (!query.data || denied) {
    return (
      <Screen scroll={false} edges={["top", "bottom"]} header={<AppHeader title="Chat" onBack={back} />}>
        {query.isPending ? (
          <StatusBlock variant="loading" label="Memuat percakapan…" />
        ) : (
          <StatusBlock
            variant="error"
            error={query.error}
            title="Percakapan tidak tersedia"
            retryLabel="Coba lagi"
            onRetry={() => void query.refetch()}
          />
        )}
      </Screen>
    );
  }

  const { conversation, next_cursor: cursor } = query.data;
  const other = conversation.other_participant;
  const role = conversation.my_role === "quest_giver" ? "Adventurer" : "Quest Giver";
  const header = (
    <AppHeader
      align="left"
      onBack={back}
      className="border-b border-border"
      center={
        <HStack className="items-center gap-3">
          {other.photo_url ? (
            <StyledImage source={{ uri: other.photo_url }} className="h-10 w-10 rounded-full" />
          ) : (
            <VStack className="h-10 w-10 items-center justify-center rounded-full bg-accent">
              <Text bold className="text-primary">{other.full_name.slice(0, 1).toUpperCase()}</Text>
            </VStack>
          )}
          <VStack className="min-w-0 flex-1 gap-0.5">
            <HStack className="items-center gap-2">
              <Text bold numberOfLines={1} className="shrink text-foreground">{other.full_name}</Text>
              <Text size="xs" bold className="text-primary">{role}</Text>
            </HStack>
            <Text numberOfLines={1} size="sm" className="text-muted-foreground">
              {conversation.quest_title}
            </Text>
          </VStack>
        </HStack>
      }
    />
  );

  return (
    <Screen
      scroll={false}
      keyboardAvoiding
      edges={["top", "bottom"]}
      header={header}
      className="bg-secondary/50"
      footer={conversation.is_read_only ? (
        <HStack className="items-center justify-center gap-2 border-t border-border p-4">
          <Ionicons name="lock-closed-outline" size={16} color={colors.textSecondary} />
          <Text size="sm" className="text-muted-foreground">Percakapan ini hanya bisa dibaca.</Text>
        </HStack>
      ) : (
        <ChatComposer
          key={conversation.id}
          conversation={conversation}
          assignment={assignment}
          onSent={() => list.current?.scrollToOffset({ offset: 0, animated: true })}
        />
      )}
    >
      {query.isError ? (
        <StatusBlock inline variant="error" error={query.error} retryLabel="Coba lagi" onRetry={() => void query.refetch()} />
      ) : null}
      {rows.length ? (
        <FlatList
          ref={list}
          inverted
          data={rows}
          keyExtractor={(row) => row.id}
          contentContainerStyle={{ padding: 16 }}
          keyboardShouldPersistTaps="handled"
          keyboardDismissMode="on-drag"
          renderItem={({ item }) => <ChatBubble message={item} own={item.sender.id !== other.id} />}
          ListFooterComponent={cursor ? (
            <Pressable
              accessibilityRole="button"
              className="items-center py-4"
              onPress={() => earlier.mutate(cursor)}
              disabled={earlier.isPending}
            >
              {earlier.isPending ? <ActivityIndicator color={colors.primary} /> : (
                <Text size="sm" bold className="text-primary">
                  {earlier.isError ? "Coba lagi" : "Muat pesan sebelumnya"}
                </Text>
              )}
            </Pressable>
          ) : undefined}
        />
      ) : (
        <StatusBlock
          variant="empty"
          icon="chatbubbles-outline"
          title={conversation.is_read_only ? "Belum ada pesan" : `Mulai percakapan dengan ${role}`}
          body={conversation.is_read_only ? undefined : "Koordinasikan waktu dan tempat untuk quest ini."}
        />
      )}
    </Screen>
  );
}
