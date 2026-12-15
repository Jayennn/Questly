import { Ionicons } from "@expo/vector-icons";
import {
  ActivityIndicator,
  View,
  type StyleProp,
  type ViewStyle,
} from "react-native";

import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { colors, LAYOUT } from "@/constants/theme";
import { describeError } from "@/lib/api";

type IoniconName = keyof typeof Ionicons.glyphMap;

export interface StatusBlockProps {
  variant: "loading" | "empty" | "error";
  /** Loading: the label under the spinner. */
  label?: string;
  /** Empty: the icon inside the tinted disc. */
  icon?: IoniconName;
  /** Empty / error: the headline. */
  title?: string;
  /** Empty / error: the explanatory sentence. Error defaults to `describeError`. */
  body?: string;
  /** Error: the thrown value, translated by `describeError` when `body` is omitted. */
  error?: unknown;
  /** Empty: the action pill. */
  actionLabel?: string;
  onAction?: () => void;
  /** Error: the outline retry pill. */
  retryLabel?: string;
  onRetry?: () => void;
  /**
   * Drop the centred full-space wrapper and render only the block at full width,
   * for an inline error banner inside a scrolling form.
   */
  inline?: boolean;
  style?: StyleProp<ViewStyle>;
}

/**
 * The shared loading / empty / error presentation.
 *
 * Every root is a plain `View`, never `Box`: `VirtualizedList` clones a
 * `ListEmptyComponent` with a `style` array, and on web `Box` renders a raw
 * `div` that cannot take an RN style array. A `View` root lets a screen pass a
 * status block straight to `ListEmptyComponent`.
 *
 * The error variant uses the app's standard destructive surface
 * (`rounded-2xl bg-destructive/10 p-4`, `text-destructive`) with an outline retry
 * pill, so a failed read and a refused write share one visual language.
 */
export function StatusBlock({
  variant,
  label,
  icon = "sparkles-outline",
  title,
  body,
  error,
  actionLabel,
  onAction,
  retryLabel = "Try again",
  onRetry,
  inline = false,
  style,
}: StatusBlockProps) {
  if (variant === "loading") {
    return (
      <View
        className={
          inline
            ? "w-full items-center gap-3 py-6"
            : "flex-1 items-center justify-center gap-3 px-6 py-10"
        }
        style={style}
      >
        <ActivityIndicator color={colors.primary} />
        {label ? (
          <Text size="sm" className="text-center text-tertiary-foreground">
            {label}
          </Text>
        ) : null}
      </View>
    );
  }

  if (variant === "empty") {
    return (
      <View
        className={
          inline
            ? "w-full items-center gap-2 py-6"
            : "flex-1 items-center justify-center gap-2 px-6 py-10"
        }
        style={style}
      >
        <View className="mb-1 h-14 w-14 items-center justify-center rounded-full bg-accent">
          <Ionicons name={icon} size={24} color={colors.primary} />
        </View>
        {title ? (
          <Text
            size="md"
            bold
            className="text-center tracking-tight text-foreground"
          >
            {title}
          </Text>
        ) : null}
        {body ? (
          <Text
            size="sm"
            className="max-w-72 text-center leading-relaxed text-tertiary-foreground"
          >
            {body}
          </Text>
        ) : null}
        {actionLabel && onAction ? (
          <Pressable
            className="mt-2 rounded-full bg-primary px-5 py-2.5"
            onPress={onAction}
            accessibilityRole="button"
            accessibilityLabel={actionLabel}
          >
            <Text size="xs" bold className="text-primary-foreground">
              {actionLabel}
            </Text>
          </Pressable>
        ) : null}
      </View>
    );
  }

  const message =
    body ?? (error === undefined ? "Something went wrong" : describeError(error));

  return (
    <View
      className={
        inline
          ? "w-full"
          : "flex-1 items-center justify-center px-6 py-10"
      }
      style={style}
    >
      <View
        className={`${LAYOUT.statusError} ${inline ? "" : "w-full max-w-md"} gap-3`}
        accessibilityRole="alert"
      >
        <HStack className="items-center gap-2.5">
          <Ionicons
            name="cloud-offline-outline"
            size={18}
            color={colors.error}
          />
          <Text size="sm" bold className="flex-1 text-destructive">
            {title ?? "Something went wrong"}
          </Text>
        </HStack>
        <Text size="xs" className="leading-snug text-destructive">
          {message}
        </Text>
        {onRetry ? (
          <Pressable
            className="self-start rounded-full border border-destructive/30 px-4 py-2"
            onPress={onRetry}
            accessibilityRole="button"
            accessibilityLabel={retryLabel}
          >
            <Text size="xs" bold className="text-destructive">
              {retryLabel}
            </Text>
          </Pressable>
        ) : null}
      </View>
    </View>
  );
}
