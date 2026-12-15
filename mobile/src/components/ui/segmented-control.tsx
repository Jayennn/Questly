import { Ionicons } from "@expo/vector-icons";
import { useEffect, useRef, useState } from "react";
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

interface SegmentLayout {
  x: number;
  width: number;
}

/**
 * A two-or-more way switch with a spring thumb.
 *
 * Measures each segment's `{ x, width }` directly from `onLayout` so the thumb
 * position is always exact (never `NaN` when layout events arrive out of order)
 * and snaps cleanly on initial mount before springing on user taps.
 */
export function SegmentedControl<T extends string>({
  value,
  options,
  onChange,
  accessibilityLabel,
  fullWidth = false,
  className,
}: {
  value: T;
  options: readonly SegmentedOption<T>[];
  onChange: (value: T) => void;
  accessibilityLabel?: string;
  /** Stretch across the full parent width with equal-width tabs. */
  fullWidth?: boolean;
  className?: string;
}) {
  const { reduced } = useMotionConfig();
  const [layouts, setLayouts] = useState<Record<number, SegmentLayout>>({});
  const hasAnimated = useRef(false);
  const selectedIndex = Math.max(
    0,
    options.findIndex((option) => option.value === value),
  );

  const selectedLayout = layouts[selectedIndex];
  const measured =
    selectedLayout !== undefined && selectedLayout.width > 0;

  const translateX = useSharedValue(0);
  const thumbWidth = useSharedValue(0);

  useEffect(() => {
    if (!selectedLayout || selectedLayout.width <= 0) {
      return;
    }
    const targetX = Math.max(0, selectedLayout.x - 3);
    const targetW = selectedLayout.width;

    if (reduced || !hasAnimated.current) {
      translateX.set(targetX);
      thumbWidth.set(targetW);
      hasAnimated.current = true;
      return;
    }
    translateX.set(withSpring(targetX, SPRING_SNAPPY));
    thumbWidth.set(withSpring(targetW, SPRING_SNAPPY));
  }, [reduced, selectedLayout, thumbWidth, translateX]);

  const thumbStyle = useAnimatedStyle(() => ({
    width: thumbWidth.value,
    transform: [{ translateX: translateX.value }],
  }));

  return (
    <View
      className={`flex-row rounded-full bg-secondary p-[3px] ${
        fullWidth ? "w-full" : "self-start"
      } ${className ?? ""}`}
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
              const { x, width } = event.nativeEvent.layout;
              setLayouts((current) => {
                const prev = current[index];
                if (prev && prev.x === x && prev.width === width) {
                  return current;
                }
                return { ...current, [index]: { x, width } };
              });
            }}
            className={`flex-row items-center justify-center gap-1.5 rounded-full ${
              fullWidth ? "flex-1 px-3 py-2.5" : "shrink-0 px-3.5 py-2"
            }`}
            accessibilityRole="button"
            accessibilityState={{ selected }}
          >
            {option.icon ? (
              <Ionicons
                name={option.icon}
                size={15}
                color={selected ? colors.background : colors.textTertiary}
              />
            ) : null}
            <Text
              size={fullWidth ? "sm" : "xs"}
              bold
              numberOfLines={1}
              className={
                selected ? "text-primary-foreground" : "text-muted-foreground"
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
