import { Ionicons } from "@expo/vector-icons";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import {
  BackHandler,
  KeyboardAvoidingView,
  Modal,
  PanResponder,
  Platform,
  useWindowDimensions,
  View,
} from "react-native";
import Animated, {
  Easing,
  Extrapolation,
  interpolate,
  useAnimatedStyle,
  useSharedValue,
  withSpring,
  withTiming,
} from "react-native-reanimated";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { ABSOLUTE_FILL } from "@/components/motion/animations";
import { Box } from "@/components/ui/box";
import { Heading } from "@/components/ui/heading";
import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import {
  motionDuration,
  SHEET_EXIT_MS,
  SPRING_SHEET,
  useMotionConfig,
} from "@/lib/motion";

export interface AppBottomSheetProps {
  /** Whether the sheet is open. */
  visible: boolean;
  /** Called once the sheet finishes dismissing (or immediately on reduced motion). */
  onClose: () => void;
  /** Header title shown beside the close button. */
  title?: string;
  /** Optional subtitle under the title. */
  subtitle?: string;
  /**
   * Presentation mode:
   * - `"modal"` (default): wraps in React Native `<Modal transparent>`.
   * - `"inline"`: renders directly in the current route (use inside Expo Router
   *   `transparentModal` routes so there is only one modal/scrim layer).
   */
  presentation?: "modal" | "inline";
  /**
   * Target height fraction of the viewport (default `0.9` = 90% near full-screen).
   * Always clamped so the top edge clears the status bar safe area.
   */
  heightRatio?: number;
  /**
   * When true (default), the sheet stretches to its full `heightRatio` so rich
   * scrollable content (lists, detail pages, forms) has maximum breathing room.
   * Set false for compact auto-height sheets.
   */
  fullHeight?: boolean;
  /** Optional sticky footer anchored above the bottom safe area. */
  footer?: ReactNode;
  /** Accessibility label for the close button & backdrop. */
  closeLabel?: string;
  /** Main sheet body (caller supplies ScrollView/FlatList or content). */
  children: ReactNode;
}

/**
 * The app's unified, brand-blue accented bottom sheet.
 *
 * - Soft translucent brand-blue backdrop (`bg-primary-dark/25`) — never heavy black.
 * - Near full-screen height (~90%) clamped safely below the status bar and above
 *   the home indicator / Android navigation bar via `useSafeAreaInsets()`.
 * - Drag-down-to-close on the handle + header zone (so inner scroll views never
 *   fight the dismiss gesture), spring entrance, tap-backdrop dismissal, and
 *   `KeyboardAvoidingView` so inputs stay visible above the software keyboard.
 */
export function AppBottomSheet({
  visible,
  onClose,
  title,
  subtitle,
  presentation = "modal",
  heightRatio = 0.9,
  fullHeight = true,
  footer,
  closeLabel = "Close",
  children,
}: AppBottomSheetProps) {
  const { reduced } = useMotionConfig();
  const window = useWindowDimensions();
  const insets = useSafeAreaInsets();
  const [rendered, setRendered] = useState(visible);
  const [closing, setClosing] = useState(false);

  const sheetHeight = Math.max(
    320,
    Math.min(
      Math.round(window.height * heightRatio),
      window.height - Math.max(insets.top, 16) - 12,
    ),
  );
  const travelRef = useRef(sheetHeight);
  useEffect(() => {
    travelRef.current = sheetHeight;
  }, [sheetHeight]);

  const translateY = useSharedValue(sheetHeight);
  const fade = useSharedValue(0);

  const requestClose = useCallback(() => {
    if (presentation === "inline") {
      setClosing(true);
      return;
    }
    onClose();
  }, [onClose, presentation]);

  useEffect(() => {
    if (presentation !== "inline" || !visible) {
      return;
    }
    const sub = BackHandler.addEventListener("hardwareBackPress", () => {
      requestClose();
      return true;
    });
    return () => sub.remove();
  }, [presentation, requestClose, visible]);

  useEffect(() => {
    if (!visible) {
      return;
    }
    const frame = requestAnimationFrame(() => setRendered(true));
    return () => cancelAnimationFrame(frame);
  }, [visible]);

  useEffect(() => {
    if (!rendered) {
      return;
    }

    if (visible && !closing) {
      if (reduced) {
        fade.set(0);
        fade.set(
          withTiming(1, {
            duration: motionDuration(true, "enter"),
            easing: Easing.out(Easing.cubic),
          }),
        );
      } else {
        translateY.set(travelRef.current);
        translateY.set(withSpring(0, SPRING_SHEET));
      }
      return;
    }

    if (closing && presentation === "inline") {
      const duration = reduced ? motionDuration(true, "exit") : SHEET_EXIT_MS;
      if (reduced) {
        fade.set(
          withTiming(0, {
            duration,
            easing: Easing.in(Easing.quad),
          }),
        );
      } else {
        translateY.set(
          withTiming(travelRef.current, {
            duration,
            easing: Easing.in(Easing.quad),
          }),
        );
      }
      const timer = setTimeout(() => onClose(), duration);
      return () => clearTimeout(timer);
    }

    if (!visible && presentation === "modal") {
      const duration = reduced ? motionDuration(true, "exit") : SHEET_EXIT_MS;
      if (reduced) {
        fade.set(
          withTiming(0, {
            duration,
            easing: Easing.in(Easing.quad),
          }),
        );
      } else {
        translateY.set(
          withTiming(travelRef.current, {
            duration,
            easing: Easing.in(Easing.quad),
          }),
        );
      }
      const timer = setTimeout(() => setRendered(false), duration + 30);
      return () => clearTimeout(timer);
    }
  }, [closing, fade, onClose, presentation, reduced, rendered, translateY, visible]);

  const panResponder = useMemo(
    () =>
      PanResponder.create({
        onMoveShouldSetPanResponder: (_event, gesture) =>
          !reduced &&
          gesture.dy > 6 &&
          Math.abs(gesture.dy) > Math.abs(gesture.dx),
        onPanResponderMove: (_event, gesture) => {
          translateY.set(Math.max(0, gesture.dy));
        },
        onPanResponderRelease: (_event, gesture) => {
          if (gesture.dy > 110 || gesture.vy > 0.75) {
            requestClose();
          } else {
            translateY.set(withSpring(0, SPRING_SHEET));
          }
        },
        onPanResponderTerminate: () => {
          translateY.set(withSpring(0, SPRING_SHEET));
        },
      }),
    [reduced, requestClose, translateY],
  );

  const backdropStyle = useAnimatedStyle(() => ({
    opacity: reduced
      ? fade.value
      : interpolate(
          translateY.value,
          [0, sheetHeight],
          [1, 0],
          Extrapolation.CLAMP,
        ),
  }));

  const sheetStyle = useAnimatedStyle(() => ({
    transform: [{ translateY: reduced ? 0 : translateY.value }],
    opacity: reduced ? fade.value : 1,
  }));

  if (!rendered) {
    return null;
  }

  const content = (
    <KeyboardAvoidingView
      className="flex-1 justify-end"
      behavior={Platform.OS === "ios" ? "padding" : "height"}
    >
      {/* Brand-blue soft translucent backdrop — never harsh black */}
      <Animated.View
        pointerEvents="none"
        style={[ABSOLUTE_FILL, backdropStyle]}
      >
        <Box className="flex-1 bg-primary-dark/25" />
      </Animated.View>

      <Pressable
        className="absolute inset-0"
        onPress={requestClose}
        accessibilityRole="button"
        accessibilityLabel={closeLabel}
      />

      <Animated.View
        style={[
          {
            width: "100%",
            height: fullHeight ? sheetHeight : undefined,
            maxHeight: sheetHeight,
            overflow: "hidden",
          },
          sheetStyle,
        ]}
      >
        <VStack className="flex-1 rounded-t-3xl border-x border-t border-primary/15 bg-background">
          {/* Drag Handle + Header Zone (owns the swipe-down gesture) */}
          <VStack
            className="gap-3 border-b border-border/80 px-5 pt-3 pb-3.5"
            {...panResponder.panHandlers}
          >
            <Box className="h-1.5 w-12 self-center rounded-full bg-primary/30" />

            <HStack className="items-center justify-between gap-3">
              <VStack className="min-w-0 flex-1 gap-0.5">
                {title ? (
                  <Heading
                    size="lg"
                    bold
                    className="tracking-tight text-foreground"
                    numberOfLines={1}
                  >
                    {title}
                  </Heading>
                ) : null}
                {subtitle ? (
                  <Text
                    size="xs"
                    className="text-muted-foreground"
                    numberOfLines={1}
                  >
                    {subtitle}
                  </Text>
                ) : null}
              </VStack>

              <Pressable
                className="h-10 w-10 items-center justify-center rounded-full bg-accent active:opacity-75"
                onPress={requestClose}
                hitSlop={8}
                accessibilityRole="button"
                accessibilityLabel={closeLabel}
              >
                <Ionicons name="close" size={20} color={colors.primary} />
              </Pressable>
            </HStack>
          </VStack>

          {/* Body */}
          <Box className="min-h-0 flex-1">{children}</Box>

          {/* Sticky Footer (respects bottom safe area) */}
          {footer ? (
            <Box
              className="border-t border-border bg-background px-5 pt-3"
              style={{ paddingBottom: Math.max(insets.bottom, 16) }}
            >
              {footer}
            </Box>
          ) : (
            <Box style={{ height: Math.max(insets.bottom, 12) }} />
          )}
        </VStack>
      </Animated.View>
    </KeyboardAvoidingView>
  );

  if (presentation === "inline") {
    return <View className="flex-1">{content}</View>;
  }

  return (
    <Modal
      visible={rendered}
      transparent
      animationType="none"
      statusBarTranslucent
      onRequestClose={requestClose}
    >
      {content}
    </Modal>
  );
}
