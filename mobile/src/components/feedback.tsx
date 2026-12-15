import { Ionicons } from "@expo/vector-icons";
import { type StyleProp, type ViewStyle } from "react-native";

import Animated from "react-native-reanimated";

import {
  enterFade,
  exitFade,
  layoutTransition,
} from "@/components/motion/animations";
import { HStack } from "@/components/ui/hstack";
import { Text } from "@/components/ui/text";
import { colors } from "@/constants/theme";
import { useMotionConfig } from "@/lib/motion";

/**
 * A write that the server refused, inside the form that submitted it.
 *
 * Distinct from `StatusBlock`'s error variant on purpose: a failed read has a
 * whole screen to explain itself on, while a failed login must sit directly
 * above the button the user is about to press again, in a frame that does not
 * push the fields off screen. Hence a banner rather than a centred block.
 */
export function SubmitError({
  message,
  style,
}: {
  message: string;
  style?: StyleProp<ViewStyle>;
}) {
  const { reduced } = useMotionConfig();

  return (
    <Animated.View
      layout={layoutTransition(reduced)}
      entering={enterFade(reduced)}
      exiting={exitFade(reduced)}
      style={style}
    >
      <HStack
        className="items-center gap-2.5 rounded-2xl bg-destructive/10 p-4"
        accessibilityRole="alert"
      >
        <Ionicons
          name="alert-circle-outline"
          size={18}
          color={colors.error}
        />
        <Text size="sm" className="flex-1 leading-snug text-destructive">
          {message}
        </Text>
      </HStack>
    </Animated.View>
  );
}
