import { useEffect, useState, type ReactNode } from "react";
import { KeyboardAvoidingView, Modal, Platform } from "react-native";
import Animated, {
  Easing,
  useAnimatedStyle,
  useSharedValue,
  withTiming,
} from "react-native-reanimated";

import { ABSOLUTE_FILL } from "@/components/motion/animations";
import { Box } from "@/components/ui/box";
import { Pressable } from "@/components/ui/pressable";
import { motionDuration, useMotionConfig } from "@/lib/motion";

/**
 * A modal that can animate out.
 *
 * React Native's `animationType="fade"` only covers the entrance: setting
 * `visible={false}` removes the modal immediately, so the exit is a cut. This
 * component keeps the modal mounted for the exit, runs a faster fade on both the
 * scrim and the panel, then unmounts.
 *
 * Reduced Motion keeps the opacity fade and drops the scale; a fade is still a
 * state change the user needs to perceive, while a zoom is exactly what the
 * setting asks us not to do.
 */
export function MotionModal({
  visible,
  onRequestClose,
  children,
  contentClassName = "w-full max-w-[420px] gap-3 rounded-3xl border border-primary/15 bg-background p-5",
  closeOnBackdrop = false,
}: {
  visible: boolean;
  onRequestClose: () => void;
  children: ReactNode;
  contentClassName?: string;
  closeOnBackdrop?: boolean;
}) {
  const { reduced } = useMotionConfig();
  const [rendered, setRendered] = useState(visible);
  const opacity = useSharedValue(0);
  const scale = useSharedValue(reduced ? 1 : 0.96);

  useEffect(() => {
    if (!visible) {
      return;
    }
    // One frame, not a synchronous setState: this effect exists to let a modal
    // that is not yet mounted join the tree before its entrance runs.
    const frame = requestAnimationFrame(() => setRendered(true));
    return () => cancelAnimationFrame(frame);
  }, [visible]);

  useEffect(() => {
    if (!rendered) {
      return;
    }

    if (visible) {
      const duration = motionDuration(reduced, "enter");
      opacity.value = withTiming(1, {
        duration,
        easing: Easing.out(Easing.cubic),
      });
      if (reduced) {
        scale.value = 1;
      } else {
        scale.value = withTiming(1, {
          duration,
          easing: Easing.out(Easing.cubic),
        });
      }
      return;
    }

    const duration = motionDuration(reduced, "exit");
    opacity.value = withTiming(0, {
      duration,
      easing: Easing.in(Easing.quad),
    });
    if (!reduced) {
      scale.value = withTiming(0.97, {
        duration,
        easing: Easing.in(Easing.quad),
      });
    }
    const timer = setTimeout(() => setRendered(false), duration + 30);
    return () => clearTimeout(timer);
  }, [opacity, reduced, rendered, scale, visible]);

  const backdropStyle = useAnimatedStyle(() => ({
    opacity: opacity.value,
  }));

  const contentStyle = useAnimatedStyle(() => ({
    opacity: opacity.value,
    transform: [{ scale: scale.value }],
  }));

  if (!rendered) {
    return null;
  }

  return (
    <Modal
      visible={rendered}
      transparent
      animationType="none"
      statusBarTranslucent
      onRequestClose={onRequestClose}
    >
      <KeyboardAvoidingView
        className="flex-1 items-center justify-center p-6"
        behavior={Platform.OS === "ios" ? "padding" : "height"}
      >
        <Animated.View
          pointerEvents="none"
          style={[ABSOLUTE_FILL, backdropStyle]}
        >
          <Box className="flex-1 bg-primary-dark/25" />
        </Animated.View>

        {closeOnBackdrop ? (
          <Pressable
            className="absolute inset-0"
            onPress={onRequestClose}
            accessibilityRole="button"
            accessibilityLabel="Close dialog"
          />
        ) : null}

        <Animated.View
          style={[{ width: "100%", alignItems: "center" }, contentStyle]}
        >
          <Box className={`${contentClassName} border border-primary/15`}>
            {children}
          </Box>
        </Animated.View>
      </KeyboardAvoidingView>
    </Modal>
  );
}
