import { Ionicons } from "@expo/vector-icons";
import { router, useLocalSearchParams } from "expo-router";
import { useEffect, useState } from "react";
import {
  ActivityIndicator,
  BackHandler,
  Pressable as RNPressable,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Box } from "@/components/ui/box";
import { HStack } from "@/components/ui/hstack";
import { StyledImage } from "@/components/ui/interop";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeModeration, formatFileSize } from "@/lib/evidence";
import { formatRelative } from "@/lib/format";
import { useQuestEvidence } from "@/lib/queries";

/**
 * Full-screen proof-of-work image viewer for one quest.
 *
 * Mounted as its own route (reached via `router.replace` from the quest sheet)
 * rather than an inline `<Modal>` inside `QuestDetailSheet`: on Android, the
 * bottom sheet is a Material3 dialog window that sits above the Activity, so an
 * inline modal renders behind the sheet instead of over it. Replacing unmounts
 * the sheet cleanly, and closing returns to `/quest/<id>`.
 */
export default function QuestEvidencePreviewRoute() {
  const { id, index: rawIndex } = useLocalSearchParams<{
    id: string;
    index?: string;
  }>();
  const parsed = Number.parseInt(rawIndex ?? "0", 10);
  const [index, setIndex] = useState(
    Number.isFinite(parsed) && parsed >= 0 ? parsed : 0,
  );
  const insets = useSafeAreaInsets();
  const listing = useQuestEvidence(id);
  const photos = listing.data?.results ?? [];

  const close = () => {
    if (id) {
      router.replace(`/quest/${id}`);
    } else if (router.canGoBack()) {
      router.back();
    } else {
      router.replace("/explore");
    }
  };

  useEffect(() => {
    const sub = BackHandler.addEventListener("hardwareBackPress", () => {
      close();
      return true;
    });
    return () => sub.remove();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  const safeIndex =
    photos.length > 0 ? Math.min(Math.max(index, 0), photos.length - 1) : 0;
  const activePhoto = photos[safeIndex] ?? null;
  const activeNote = activePhoto
    ? describeModeration(
        activePhoto.moderation_status,
        activePhoto.moderation_reason,
      )
    : null;

  return (
    <VStack className="flex-1 bg-foreground">
      <HStack
        className="items-center justify-between px-4 pb-3"
        style={{ paddingTop: Math.max(insets.top, 12) + 8 }}
      >
        <Text size="sm" bold className="text-background">
          {photos.length > 0 ? `${safeIndex + 1} / ${photos.length}` : "Proof"}
        </Text>
        <RNPressable
          onPress={close}
          hitSlop={10}
          accessibilityRole="button"
          accessibilityLabel="Close photo preview"
          className="h-10 w-10 items-center justify-center rounded-full bg-background/15"
        >
          <Ionicons name="close" size={22} color={colors.background} />
        </RNPressable>
      </HStack>

      <Box className="flex-1 items-center justify-center px-2">
        {listing.isPending ? (
          <ActivityIndicator color={colors.background} />
        ) : activePhoto ? (
          <StyledImage
            source={{ uri: activePhoto.url }}
            className="h-full w-full"
            contentFit="contain"
            accessibilityLabel={`Full-screen completion photo, ${formatFileSize(
              activePhoto.byte_size,
            )}`}
          />
        ) : (
          <Text size="sm" className="text-background/80">
            Photo not available.
          </Text>
        )}
      </Box>

      {activePhoto ? (
        <VStack
          className="gap-2 px-5 pt-3"
          style={{ paddingBottom: Math.max(insets.bottom, 16) + 8 }}
        >
          {activeNote ? (
            <Text size="xs" className="text-warning">
              {activeNote}
            </Text>
          ) : null}
          <HStack className="items-center justify-between">
            <Text size="xs" className="text-background/80">
              {formatRelative(activePhoto.created_at)} ·{" "}
              {formatFileSize(activePhoto.byte_size)}
            </Text>

            {photos.length > 1 ? (
              <HStack className="gap-2">
                <RNPressable
                  onPress={() => setIndex((i) => Math.max(0, i - 1))}
                  disabled={safeIndex <= 0}
                  accessibilityRole="button"
                  accessibilityLabel="Previous photo"
                  className={`h-10 w-10 items-center justify-center rounded-full bg-background/15 ${
                    safeIndex <= 0 ? "opacity-35" : ""
                  }`}
                >
                  <Ionicons
                    name="chevron-back"
                    size={20}
                    color={colors.background}
                  />
                </RNPressable>
                <RNPressable
                  onPress={() =>
                    setIndex((i) => Math.min(photos.length - 1, i + 1))
                  }
                  disabled={safeIndex >= photos.length - 1}
                  accessibilityRole="button"
                  accessibilityLabel="Next photo"
                  className={`h-10 w-10 items-center justify-center rounded-full bg-background/15 ${
                    safeIndex >= photos.length - 1 ? "opacity-35" : ""
                  }`}
                >
                  <Ionicons
                    name="chevron-forward"
                    size={20}
                    color={colors.background}
                  />
                </RNPressable>
              </HStack>
            ) : null}
          </HStack>
        </VStack>
      ) : null}
    </VStack>
  );
}
