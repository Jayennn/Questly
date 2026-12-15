import type { ReactNode } from "react";

import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";

/**
 * A section title row inside a screen or card.
 *
 * `Text size="sm" bold text-foreground` on the left, with either a text action
 * (`size="xs" font-semibold text-primary`, as a pressable pill) or a custom right
 * slot such as an information icon.
 */
export function SectionHeader({
  title,
  actionLabel,
  onAction,
  right,
  className,
}: {
  title: string;
  actionLabel?: string;
  onAction?: () => void;
  right?: ReactNode;
  className?: string;
}) {
  return (
    <HStack className={`items-center justify-between gap-3 ${className ?? ""}`}>
      <Text size="sm" bold className="flex-1 text-foreground" numberOfLines={1}>
        {title}
      </Text>
      {actionLabel && onAction ? (
        <Pressable
          className="rounded-full bg-accent px-3 py-1"
          onPress={onAction}
          accessibilityRole="button"
          accessibilityLabel={actionLabel}
        >
          <Text size="xs" className="font-semibold text-primary">
            {actionLabel}
          </Text>
        </Pressable>
      ) : right ? (
        <HStack className="shrink-0 items-center">{right}</HStack>
      ) : null}
    </HStack>
  );
}
