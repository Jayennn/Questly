import { Ionicons } from "@expo/vector-icons";
import { useEffect, useRef } from "react";

import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { colors } from "@/constants/theme";

/**
 * The "it saved" line, for every screen that writes something.
 *
 * A banner rather than a toast library: the app has no toast system, and adding
 * one for a handful of confirmations would be a dependency with its own
 * positioning, gesture and accessibility bugs. It dismisses itself, so the
 * screen returns to the state it would be in anyway — this is a confirmation,
 * not a message the user must clear.
 */
export function SuccessBanner({
  message,
  onDismiss,
  timeoutMs = 3000,
}: {
  message: string;
  onDismiss: () => void;
  timeoutMs?: number;
}) {
  // The latest handler in a ref, so an inline `onDismiss` does not restart the
  // timer on every render of the screen behind it — a query refetch every
  // second would otherwise keep a three-second banner on screen forever.
  const dismiss = useRef(onDismiss);

  useEffect(() => {
    dismiss.current = onDismiss;
  }, [onDismiss]);

  useEffect(() => {
    const timer = setTimeout(() => dismiss.current(), timeoutMs);
    return () => clearTimeout(timer);
  }, [timeoutMs]);

  return (
    <HStack
      className="mt-2 items-center gap-2 rounded-lg bg-success/15 px-3 py-2.5"
      accessibilityRole="alert"
    >
      <Ionicons name="checkmark-circle" size={16} color={colors.success} />
      <Text size="xs" className="flex-1 font-medium text-success">
        {message}
      </Text>
      <Pressable
        onPress={onDismiss}
        hitSlop={8}
        accessibilityRole="button"
        accessibilityLabel="Dismiss message"
      >
        <Ionicons name="close" size={14} color={colors.success} />
      </Pressable>
    </HStack>
  );
}
