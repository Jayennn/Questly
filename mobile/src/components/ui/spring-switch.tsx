import { useEffect } from "react";
import { Pressable } from "react-native";
import Animated, {
  useAnimatedStyle,
  useSharedValue,
  withSpring,
} from "react-native-reanimated";

import { Box } from "@/components/ui/box";
import { SPRING_SNAPPY, useMotionConfig } from "@/lib/motion";

/**
 * The app's switch, with a spring thumb.
 *
 * React Native's `Switch` animates natively and cannot read this app's tokens;
 * its web renderer also paints a teal knob from its own defaults. This control
 * paints the same three tokens on every platform and uses the same spring as the
 * segmented control, so "toggle" feels like one system.
 *
 * Reduced Motion snaps the thumb. The control still changes state on press; it
 * just does not travel.
 */
export function SpringSwitch({
  value,
  onValueChange,
  disabled = false,
  accessibilityLabel,
}: {
  value: boolean;
  onValueChange?: (value: boolean) => void;
  disabled?: boolean;
  accessibilityLabel?: string;
}) {
  const { reduced } = useMotionConfig();
  const progress = useSharedValue(value ? 1 : 0);

  useEffect(() => {
    progress.value = reduced
      ? value
        ? 1
        : 0
      : withSpring(value ? 1 : 0, SPRING_SNAPPY);
  }, [progress, reduced, value]);

  const fillStyle = useAnimatedStyle(() => ({ opacity: progress.value }));

  // 48px track, 24px thumb, 2px inset on each side: 20px of travel.
  const thumbStyle = useAnimatedStyle(() => ({
    transform: [{ translateX: progress.value * 20 }],
  }));

  return (
    <Pressable
      onPress={() => {
        if (!disabled) {
          onValueChange?.(!value);
        }
      }}
      disabled={disabled}
      hitSlop={6}
      accessibilityRole="switch"
      accessibilityLabel={accessibilityLabel}
      accessibilityState={{ checked: value, disabled }}
    >
      <Box className="h-7 w-12 rounded-full bg-border">
        <Animated.View
          pointerEvents="none"
          style={[
            {
              position: "absolute",
              top: 0,
              left: 0,
              right: 0,
              bottom: 0,
            },
            fillStyle,
          ]}
        >
          <Box className="h-full w-full rounded-full bg-primary" />
        </Animated.View>
        <Animated.View
          pointerEvents="none"
          style={[
            { position: "absolute", top: 2, left: 2, width: 24, height: 24 },
            thumbStyle,
          ]}
        >
          <Box className="h-full w-full rounded-full border border-border bg-background" />
        </Animated.View>
      </Box>
    </Pressable>
  );
}
