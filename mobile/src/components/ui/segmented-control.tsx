import { Ionicons } from "@expo/vector-icons";
import { useEffect, useState } from "react";
import { View } from "react-native";
import Animated, {
  useAnimatedStyle,
  useSharedValue,
  withSpring,
} from "react-native-reanimated";

import { Box } from "@/components/ui/box";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { colors } from "@/constants/theme";
import { SPRING_SNAPPY, useMotionConfig } from "@/lib/motion";

export interface SegmentedOption<T extends string> {
  value: T;
  label: string;
  icon?: keyof typeof Ionicons.glyphMap;
}

/**
 * A two-or-more way switch with a spring thumb.
 *
 * The thumb is a separate view that slides on the UI thread; the labels above it
 * only change colour. That split is why the active pill can move while the
 * labels remain hittable — the thumb never covers the Pressables.
 *
 * Each segment is measured individually rather than assumed equal: a label like
 * "Unread (9)" is wider than "All", and forcing equal widths wrapped the longer
 * one onto two lines. The thumb follows the selected segment's measured left
 * offset and width.
 */
export function SegmentedControl<T extends string>({
  value,
  options,
  onChange,
  accessibilityLabel,
  className,
}: {
  value: T;
  options: readonly SegmentedOption<T>[];
  onChange: (value: T) => void;
  accessibilityLabel?: string;
  className?: string;
}) {
  const { reduced } = useMotionConfig();
  const [widths, setWidths] = useState<number[]>([]);
  const selectedIndex = Math.max(
    0,
    options.findIndex((option) => option.value === value),
  );

  const offset = widths
    .slice(0, selectedIndex)
    .reduce((sum, width) => sum + width, 0);
  const selectedWidth = widths[selectedIndex] ?? 0;

  const translateX = useSharedValue(0);
  const thumbWidth = useSharedValue(0);

  useEffect(() => {
    if (selectedWidth === 0) {
      return;
    }
    if (reduced) {
      translateX.value = offset;
      thumbWidth.value = selectedWidth;
      return;
    }
    translateX.value = withSpring(offset, SPRING_SNAPPY);
    thumbWidth.value = withSpring(selectedWidth, SPRING_SNAPPY);
  }, [offset, reduced, selectedWidth, thumbWidth, translateX]);

  const thumbStyle = useAnimatedStyle(() => ({
    width: thumbWidth.value,
    transform: [{ translateX: translateX.value }],
  }));

  const measured = selectedWidth > 0;

  return (
    <View
      className={`flex-row rounded-full bg-secondary p-[3px] ${className ?? ""}`}
      accessibilityRole="tablist"
      accessibilityLabel={accessibilityLabel}
    >
      {measured ? (
        <Animated.View
          pointerEvents="none"
          style={[
            {
              position: "absolute",
              top: 3,
              bottom: 3,
              left: 3,
            },
            thumbStyle,
          ]}
        >
          <Box className="h-full w-full rounded-full bg-primary" />
        </Animated.View>
      ) : null}

      {options.map((option, index) => {
        const selected = option.value === value;
        return (
          <Pressable
            key={option.value}
            onPress={() => onChange(option.value)}
            onLayout={(event) => {
              const width = event.nativeEvent.layout.width;
              setWidths((current) => {
                if (current[index] === width) {
                  return current;
                }
                const next = [...current];
                next[index] = width;
                return next;
              });
            }}
            className="flex-row shrink-0 items-center justify-center gap-1 rounded-full px-3 py-1.5"
            accessibilityRole="button"
            accessibilityState={{ selected }}
          >
            {option.icon ? (
              <Ionicons
                name={option.icon}
                size={14}
                color={selected ? colors.background : colors.textTertiary}
              />
            ) : null}
            <Text
              size="xs"
              bold
              numberOfLines={1}
              className={
                selected ? "text-primary-foreground" : "text-tertiary-foreground"
              }
            >
              {option.label}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}
