import type { ReactNode } from "react";
import Animated from "react-native-reanimated";
import type { StyleProp, ViewStyle } from "react-native";

import {
  exitFade,
  layoutTransition,
  staggerEnter,
} from "@/components/motion/animations";
import { useMotionConfig } from "@/lib/motion";

/**
 * One row of a staggered entrance.
 *
 * `index` is the visible position, not the list index forever: callers pass the
 * FlatList's item index and `staggerDelay()` caps it at the eighth row. Set
 * `layout` when the row is one of several siblings whose insertion/removal
 * should glide rather than snap.
 */
export function Stagger({
  index = 0,
  layout = false,
  exit = false,
  style,
  children,
}: {
  index?: number;
  layout?: boolean;
  exit?: boolean;
  style?: StyleProp<ViewStyle>;
  children: ReactNode;
}) {
  const { reduced } = useMotionConfig();

  return (
    <Animated.View
      entering={staggerEnter(index, reduced)}
      exiting={exit ? exitFade(reduced) : undefined}
      layout={layout ? layoutTransition(reduced) : undefined}
      style={style}
    >
      {children}
    </Animated.View>
  );
}
