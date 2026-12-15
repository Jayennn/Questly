import { Ionicons } from "@expo/vector-icons";
import type { ReactNode } from "react";

import { Box } from "@/components/ui/box";
import { Heading } from "@/components/ui/heading";
import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { colors, LAYOUT } from "@/constants/theme";

/**
 * The standard sub-screen top bar.
 *
 * `px-5 h-14 flex-row items-center justify-between`: a circular `bg-secondary`
 * back pill, a `Heading size="lg" tracking-tight`, and an optional right slot.
 * In the default centred alignment both sides are fixed 40px slots, so the title
 * is centred on the screen rather than on whatever space the right action leaves.
 * `align="left"` keeps the title flush beside the back pill and lets the right
 * slot size to its content (for a text action such as "Mark all read").
 *
 * `inset={false}` removes the horizontal gutter for a bar that already sits
 * inside a padded list header; the height and button geometry stay identical.
 */
export function AppHeader({
  title,
  center,
  onBack,
  backIcon = "arrow-back",
  backLabel = "Go back",
  right,
  align = "center",
  inset = true,
  className,
}: {
  title?: string;
  /** Custom centre content (e.g. a wizard step indicator) instead of a title. */
  center?: ReactNode;
  onBack?: () => void;
  backIcon?: keyof typeof Ionicons.glyphMap;
  backLabel?: string;
  right?: ReactNode;
  align?: "center" | "left";
  inset?: boolean;
  className?: string;
}) {
  const back = onBack ? (
    <Pressable
      className={LAYOUT.headerButton}
      onPress={onBack}
      hitSlop={8}
      accessibilityRole="button"
      accessibilityLabel={backLabel}
    >
      <Ionicons name={backIcon} size={20} color={colors.textPrimary} />
    </Pressable>
  ) : (
    <Box className="h-10 w-10" />
  );

  if (align === "left") {
    return (
      <HStack
        className={`${LAYOUT.header} ${inset ? "" : "px-0"} ${className ?? ""}`}
      >
        {back}
        {center ? (
          <Box className="min-w-0 flex-1">{center}</Box>
        ) : (
          <Heading
            size="lg"
            bold
            className="flex-1 tracking-tight text-foreground"
            numberOfLines={1}
          >
            {title ?? ""}
          </Heading>
        )}
        {right ? <Box className="shrink-0 items-center justify-center">{right}</Box> : null}
      </HStack>
    );
  }

  return (
    <HStack
      className={`${LAYOUT.header} ${inset ? "" : "px-0"} ${className ?? ""}`}
    >
      {back}
      {center ? (
        <Box className="min-w-0 flex-1 items-center">{center}</Box>
      ) : (
        <Heading
          size="lg"
          bold
          className="flex-1 text-center tracking-tight text-foreground"
          numberOfLines={1}
        >
          {title ?? ""}
        </Heading>
      )}
      {right ? (
        <Box className="h-10 w-10 items-center justify-center">{right}</Box>
      ) : (
        <Box className="h-10 w-10" />
      )}
    </HStack>
  );
}
