import { Ionicons } from "@expo/vector-icons";
import { uuid } from "expo";
import * as ImagePicker from "expo-image-picker";
import { useRef, useState } from "react";
import { ActivityIndicator, TextInput } from "react-native";

import { Box } from "@/components/ui/box";
import { HStack } from "@/components/ui/hstack";
import { StyledImage } from "@/components/ui/interop";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { CHAT_MAX_LENGTH } from "@/lib/chat";
import { useSendMessage } from "@/lib/queries";
import type { ChatConversation, EvidenceDraft } from "@/lib/types";

export function ChatComposer({
  conversation,
  assignment,
  onSent,
}: {
  conversation: ChatConversation;
  assignment?: string;
  onSent: () => void;
}) {
  const send = useSendMessage(conversation.quest_id, assignment);
  const submitting = useRef(false);
  const [text, setText] = useState("");
  const [photo, setPhoto] = useState<EvidenceDraft>();
  const [picking, setPicking] = useState(false);
  const [photoError, setPhotoError] = useState("");
  const busy = send.isPending || picking;
  const disabled = busy || (!text.trim() && !photo);

  async function pick() {
    setPicking(true);
    setPhotoError("");
    try {
      const selected = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ["images"],
        quality: 0.85,
      });
      if (selected.canceled) return;
      const asset = selected.assets[0];
      if (asset.fileSize && asset.fileSize > 5 * 1024 * 1024) {
        setPhotoError("Ukuran foto maksimal 5 MB.");
        return;
      }
      send.reset();
      setPhoto({
        uri: asset.uri,
        name: asset.fileName ?? "chat.jpg",
        type: asset.mimeType ?? "image/jpeg",
        file: asset.file,
      });
    } catch {
      setPhotoError("Galeri tidak bisa dibuka. Coba lagi.");
    } finally {
      setPicking(false);
    }
  }

  function submit() {
    if (disabled || submitting.current) return;
    // An unedited retry uses the original UUID, even after a lost response.
    const clientId = send.isError ? send.variables.clientId : uuid.v4();
    submitting.current = true;
    send.mutate(
      { body: text.trim(), clientId, assignmentId: conversation.assignment_id, photo },
      {
        onSuccess: () => {
          setText("");
          setPhoto(undefined);
          setPhotoError("");
          onSent();
        },
        onSettled: () => {
          submitting.current = false;
        },
      },
    );
  }

  return (
    <VStack className="gap-2 border-t border-border bg-background px-4 py-3">
      {photo ? (
        <HStack className="items-center gap-3">
          <StyledImage source={{ uri: photo.uri }} className="h-14 w-14 rounded-xl" />
          <Text size="xs" className="flex-1 text-muted-foreground">
            Foto dikirim setelah lolos pemeriksaan.
          </Text>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Hapus foto"
            disabled={busy}
            hitSlop={10}
            onPress={() => { setPhoto(undefined); send.reset(); }}
          >
            <Ionicons name="close-circle" size={22} color={colors.textSecondary} />
          </Pressable>
        </HStack>
      ) : null}
      {photoError ? <Text size="sm" className="text-destructive">{photoError}</Text> : null}
      {send.isError ? (
        <HStack className="items-center gap-2">
          <Text size="sm" className="flex-1 text-destructive" accessibilityLiveRegion="polite">
            {describeError(send.error)}
          </Text>
          <Pressable accessibilityRole="button" onPress={submit} disabled={busy} hitSlop={8}>
            <Text bold size="sm" className="text-primary">Kirim ulang</Text>
          </Pressable>
        </HStack>
      ) : null}
      <HStack className="items-end gap-2.5">
        <Pressable
          className="h-11 w-11 items-center justify-center rounded-full bg-accent"
          accessibilityRole="button"
          accessibilityLabel="Lampirkan foto"
          onPress={pick}
          disabled={busy}
        >
          <Ionicons name="image-outline" color={colors.primary} size={22} />
        </Pressable>
        <Box className="flex-1 rounded-3xl border border-border bg-secondary px-4">
          <TextInput
            accessibilityLabel="Pesan"
            placeholder="Tulis pesan…"
            placeholderTextColor={colors.textSecondary}
            className="max-h-32 min-h-11 text-base text-foreground"
            style={{ paddingVertical: 10 }}
            multiline
            editable={!send.isPending}
            value={text}
            maxLength={CHAT_MAX_LENGTH}
            onChangeText={(value) => {
              if (send.isError) send.reset();
              setText(value);
            }}
          />
        </Box>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Kirim pesan"
          accessibilityState={{ disabled, busy: send.isPending }}
          disabled={disabled}
          onPress={submit}
          className={`h-11 w-11 items-center justify-center rounded-full bg-primary ${disabled && !busy ? "opacity-40" : ""}`}
        >
          {send.isPending ? <ActivityIndicator color={colors.background} /> : (
            <Ionicons name="send" color={colors.background} size={18} />
          )}
        </Pressable>
      </HStack>
    </VStack>
  );
}
