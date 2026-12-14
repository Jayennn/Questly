import { Ionicons } from "@expo/vector-icons";
import type { ReactNode } from "react";

import { Box } from "@/components/ui/box";
import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { colors } from "@/constants/theme";

/**
 * A pushed screen's bar: one side action, one centred title.
 *
 * The slots are fixed-width and symmetric so the title is centred on the screen
 * rather than on whatever is left of the row — a title that shifts when the
 * right-hand action appears is the usual failure of this layout.
 *
 * Lives here rather than in a feature folder because four screens use it: the
 * three bank-account screens and My Profile.
 */
export function ScreenHeader({
  title,
  onClose,
  closeIcon = "arrow-back",
  closeLabel = "Go back",
  right,
}: {
  title?: string;
  onClose: () => void;
  closeIcon?: keyof typeof Ionicons.glyphMap;
  closeLabel?: string;
  right?: ReactNode;
}) {
  return (
    <HStack className="items-center gap-2 py-3">
      <Pressable
        className="h-10 w-10 items-center justify-center"
        onPress={onClose}
        hitSlop={8}
        accessibilityRole="button"
        accessibilityLabel={closeLabel}
      >
        <Ionicons name={closeIcon} size={22} color={colors.textPrimary} />
      </Pressable>

      {/*
        16, not 17: "Withdrawal Bank Account Detail" is the longest title this
        bar carries, and at 17 it ellipsises between the two 40px slots on a
        420-wide screen. One size for both titles keeps them the same weight.
      */}
      <Text
        size="md"
        bold
        className="flex-1 text-center tracking-tight text-foreground"
        numberOfLines={1}
      >
        {title}
      </Text>

      <Box className="h-10 w-10 items-center justify-center">{right}</Box>
    </HStack>
  );
}
