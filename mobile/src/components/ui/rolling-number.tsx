import { useEffect, useState, type ComponentProps } from "react";
import {
  Platform,
  StyleSheet,
  View,
  type StyleProp,
  type TextStyle,
} from "react-native";
import Animated, {
  cancelAnimation,
  Easing,
  useAnimatedStyle,
  useSharedValue,
  withTiming,
} from "react-native-reanimated";

import { Text } from "@/components/ui/text";
import { DIGIT_ROLL_MS, useMotionConfig } from "@/lib/motion";

const DIGITS = ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9"];
const DEFAULT_FORMAT = (value: number) => value.toLocaleString("id-ID");

export interface RollingNumberProps {
  /** The raw number. Pass `null` while it is unknown; the placeholder shows. */
  value: number | null | undefined;
  /** Formats the number. Defaults to Indonesian grouping with no currency. */
  format?: (value: number) => string;
  /** Shown while `value` is null or not finite. */
  placeholder?: string;
  size?: ComponentProps<typeof Text>["size"];
  bold?: boolean;
  className?: string;
  style?: StyleProp<TextStyle>;
  accessibilityLabel?: string;
}

/**
 * An odometer-style number.
 *
 * Digits, and only digits, are animated. The currency prefix, grouping dots and
 * any suffix are ordinary text, so `Rp 1.250.000` keeps the exact formatting
 * `formatRupiah` produced and only the digits roll.
 *
 * Each digit is its own clipped column. The column translates on the UI thread
 * with `withTiming`; a change from 4 to 7 rolls through 5 and 6 rather than
 * cross-fading, which is what makes it read as a counter instead of a text
 * replacement. Reduced Motion assigns the final position directly.
 *
 * The width and height are measured from one rendered glyph. `tabular-nums`
 * makes every digit the same width, so switching 1 → 8 cannot shift the layout.
 */
export function RollingNumber({
  value,
  format = DEFAULT_FORMAT,
  placeholder = "—",
  size,
  bold,
  className,
  style,
  accessibilityLabel,
}: RollingNumberProps) {
  const { reduced } = useMotionConfig();

  if (value === null || value === undefined || !Number.isFinite(value)) {
    return (
      <Text
        size={size}
        bold={bold}
        className={className}
        style={StyleSheet.flatten(style)}
        accessibilityLabel={accessibilityLabel ?? placeholder}
      >
        {placeholder}
      </Text>
    );
  }

  const text = format(value);
  const flatStyle = StyleSheet.flatten(style);

  return (
    <View
      className="flex-row items-center"
      accessible
      accessibilityRole="text"
      accessibilityLabel={accessibilityLabel ?? text}
    >
      {Array.from(text).map((character, index) =>
        /\d/.test(character) ? (
          <RollingDigit
            // Position is the stable identity: the string length can change
            // when a number crosses 999 → 1000, and the digits still belong to
            // the same visual slot from the left.
            key={index}
            digit={character}
            reduced={reduced}
            size={size}
            bold={bold}
            className={className}
            style={style}
          />
        ) : (
          <Text
            key={index}
            size={size}
            bold={bold}
            className={className}
            style={flatStyle}
          >
            {character}
          </Text>
        ),
      )}
    </View>
  );
}

function RollingDigit({
  digit,
  reduced,
  size,
  bold,
  className,
  style,
}: {
  digit: string;
  reduced: boolean;
  size?: ComponentProps<typeof Text>["size"];
  bold?: boolean;
  className?: string;
  style?: StyleProp<TextStyle>;
}) {
  const [cell, setCell] = useState<{ width: number; height: number } | null>(
    null,
  );
  const position = useSharedValue(Number(digit));

  useEffect(() => {
    const next = Number(digit);
    if (reduced) {
      cancelAnimation(position);
      position.value = next;
      return;
    }
    position.value = withTiming(next, {
      duration: DIGIT_ROLL_MS,
      easing: Easing.out(Easing.cubic),
    });
  }, [digit, position, reduced]);

  const columnStyle = useAnimatedStyle(() => ({
    transform: [{ translateY: -position.value * (cell?.height ?? 0) }],
  }));

  // The gluestack Text wrapper is a raw DOM `<span>` on web and does not
  // flatten style arrays, so every style handed to it must be a flat object.
  const textStyle = StyleSheet.flatten([
    style,
    {
      fontVariant: ["tabular-nums" as const],
      textAlign: "center" as const,
    },
  ]);

  if (!cell) {
    return (
      // Measure on a `View`, not on the text itself: gluestack's `Text` is a
      // raw inline span on web, which ignores `onLayout` and reports no box.
      // The wrapper is a real flex box on every platform and measures the
      // glyph's rendered height for the clipped odometer column.
      <View
        onLayout={(event) => {
          const { width, height } = event.nativeEvent.layout;
          if (width > 0 && height > 0) {
            setCell({ width, height });
          }
        }}
      >
        <Text
          size={size}
          bold={bold}
          className={className}
          style={textStyle}
        >
          {digit}
        </Text>
      </View>
    );
  }

  return (
    <View
      style={{
        width: cell.width,
        height: cell.height,
        overflow: "hidden",
      }}
    >
      <Animated.View style={columnStyle}>
        {DIGITS.map((candidate) => (
          <Text
            key={candidate}
            size={size}
            bold={bold}
            className={className}
            style={StyleSheet.flatten([
              textStyle,
              {
                width: cell.width,
                height: cell.height,
                // On web, react-native-web passes a numeric `lineHeight`
                // through as a unitless CSS value (a multiplier, not pixels),
                // which pushes the glyph out of the clipped cell. Give CSS an
                // explicit px value; native keeps the pixel number.
                lineHeight:
                  Platform.OS === "web"
                    ? (`${cell.height}px` as unknown as number)
                    : cell.height,
              },
            ])}
          >
            {candidate}
          </Text>
        ))}
      </Animated.View>
    </View>
  );
}
