import { Ionicons } from "@expo/vector-icons";

import { HStack } from "@/components/ui/hstack";
import { StyledImage } from "@/components/ui/interop";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { chatTimestamp } from "@/lib/chat";
import type { ChatMessage } from "@/lib/types";

export function ChatBubble({ message, own }: { message: ChatMessage; own: boolean }) {
  const removed = Boolean(message.deleted_at);
  const pending = message.moderation_status === "pending";
  const note = removed ? "Pesan dihapus oleh moderator"
    : pending ? "Foto sedang diperiksa"
    : message.moderation_status === "rejected" ? "Foto tidak lolos pemeriksaan" : null;
  return (
    <VStack
      className={`my-1 max-w-[83%] gap-1.5 rounded-3xl px-4 py-2.5 ${
        own ? "self-end rounded-br-md bg-primary" : "self-start rounded-bl-md border border-border bg-card"
      }`}
    >
      {message.attachment && !removed ? (
        <StyledImage
          contentFit="contain"
          source={{ uri: message.attachment.url }}
          className="h-44 w-48 rounded-2xl"
          accessibilityLabel="Foto dalam percakapan"
        />
      ) : null}
      {message.body && !removed ? (
        <Text selectable className={own ? "text-primary-foreground" : "text-foreground"}>
          {message.body}
        </Text>
      ) : null}
      {note ? (
        <Text size="sm" className={own ? "italic text-white" : "italic text-muted-foreground"}>
          {note}
        </Text>
      ) : null}
      <HStack className="items-center gap-1 self-end">
        <Text size="xs" className={own ? "text-primary-foreground/90" : "text-muted-foreground"}>
          {chatTimestamp(message.sent_at)}
        </Text>
        {own && !note ? (
          <Ionicons
            name={message.read_at ? "checkmark-done" : "checkmark"}
            accessibilityLabel={message.read_at ? "Dibaca" : "Terkirim"}
            size={16}
            color={colors.background}
          />
        ) : null}
      </HStack>
    </VStack>
  );
}
