import { Screen } from "@/components/layout";
import { Box } from "@/components/ui/box";
import { Heading } from "@/components/ui/heading";
import { StyledImage, StyledLinearGradient } from "@/components/ui/interop";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { colors, MaxContentWidth } from "@/constants/theme";
import {
  REDUCED_ENTER_MS,
  SPRING_TICKER,
  useMotionConfig,
} from "@/lib/motion";
import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { type ComponentProps, useCallback, useEffect, useRef } from "react";
import { StyleSheet, View } from "react-native";
import Animated, {
  Easing,
  Extrapolation,
  interpolate,
  type SharedValue,
  useAnimatedStyle,
  useSharedValue,
  withSpring,
  withTiming,
} from "react-native-reanimated";
import { useSafeAreaInsets } from "react-native-safe-area-context";

/**
 * The signed-out landing screen.
 *
 * Two zones, one seam: a white canvas carrying the four things a person can do
 * here, then a white-to-blue gradient that starts on the same white so the
 * transition is invisible, and holds the wordmark and the two ways in.
 *
 * The pillars are the product's actual loop, in the order a new account meets
 * it — publish, find work, get paid, prove identity. `Earn` says escrow because
 * that is the promise the screen has to make: the money is committed before the
 * work starts, so neither side is relying on the other's goodwill.
 */

type IoniconName = ComponentProps<typeof Ionicons>["name"];

interface Pillar {
  title: string;
  icon: IoniconName;
}

const PILLARS: readonly Pillar[] = [
  { title: "Publish", icon: "megaphone" },
  { title: "Quest", icon: "compass" },
  { title: "Earn", icon: "wallet" },
  { title: "Trust", icon: "shield-checkmark" },
];

const PILLAR_COUNT = PILLARS.length;
const TICK_MS = 2_400;

/** One slot in the 3-row ticker window, in dp. */
const ROW_HEIGHT = 80;
const WINDOW_HEIGHT = ROW_HEIGHT * 3;
/**
 * Edge feather height. Deliberately shorter than a row: the ghosted neighbours
 * sit in the top and bottom slots at 16% opacity, and a mask as tall as the row
 * would erase them rather than just softening the window edge.
 */
const FADE_HEIGHT = 40;

/**
 * The wheel's wrapped offset lives in `[-1.5, 2.5)`.
 *
 * Four items on a circle: the active word is `0`, the word below it `+1`, the
 * word above it `-1`, and the fourth sits at `+2` (invisible). The jump across
 * the wrap boundary happens between `-1.5` and `+2.5`, where opacity has
 * already reached zero, so nothing visibly resets.
 */
const WRAP_THRESHOLD = PILLAR_COUNT / 2 + 0.5;
const GHOST_OPACITY = 0.16;
const NEIGHBOUR_SCALE = 0.96;
const ICON_COLLAPSED_SCALE = 0.7;

/** Signed, wrapped distance of `index` from the continuous `active` position. */
function wrappedOffset(index: number, active: number): number {
  "worklet";
  const raw = index - active;
  const wrapped = ((raw % PILLAR_COUNT) + PILLAR_COUNT) % PILLAR_COUNT;
  return wrapped >= WRAP_THRESHOLD ? wrapped - PILLAR_COUNT : wrapped;
}

export default function Welcome() {
  const insets = useSafeAreaInsets();

  return (
    /*
      One surface, two zones.

      The gradient covers the whole screen rather than starting below the
      ticker, because two stacked boxes are where a visible seam comes from: a
      white `View` ending and a gradient beginning can only meet at an edge. Here
      the top 38% of the same gradient *is* the white canvas, so there is no edge
      to see — the blue simply arrives.

      `top` only: the gradient carries the bottom inset itself, through its own
      `paddingBottom`. With `edges={["bottom"]}` the inset would be padding on the
      white `SafeAreaView` and paint a white bar under the blue.
    */
    <Screen edges={["top"]} contentContainerClassName="grow" scrollViewProps={{ bounces: false }}>
        <StyledLinearGradient
          colors={[
            colors.background,
            colors.background,
            colors.primaryVariant,
            colors.primary,
            colors.primaryDark,
          ]}
          /*
            White for the top half, then one long ramp. The flat run is what
            keeps the ticker on pure white on a tall phone, and putting the whole
            transition in the 50%→75% band — rather than starting it just under
            the ticker — is what stops the middle of the screen reading as an
            empty page with a stripe at the bottom.
          */
          locations={[0, 0.5, 0.72, 0.88, 1]}
          start={{ x: 0.5, y: 0 }}
          end={{ x: 0.5, y: 1 }}
          className="grow px-5"
          style={{ paddingBottom: insets.bottom + 20 }}
        >
          {/*
            The content column. The gradient is full-bleed — it is the screen —
            but the words are not: on a tablet in landscape a 1000 dp line of
            copy is unreadable, and the ticker would sit at the far left with a
            void beside it. `MaxContentWidth` is the ceiling the theme already
            declares; it is a no-op on every phone.
          */}
          <View
            className="w-full grow self-center"
            style={{ maxWidth: MaxContentWidth }}
          >
            {/*
              Top zone — the four pillars cycling, centred in the gradient's
              white half.

              The ticker is centred in the room above the hero block, which is
              why the white run is half the screen rather than a band under the
              header: a fixed-height ticker centred in a shorter run would drift
              onto the blue on a tall phone, and pinning it to the top instead
              leaves a void beneath it. Half a screen of white absorbs both.
            */}
            <View className="grow justify-center pt-8 pb-4">
              <PillarTicker />
            </View>

            {/*
              Bottom zone — the blue half.

              `pt-6` is on this `View` rather than on the gradient because the
              gradient's `padding-top` is dropped on web (see the note on
              `StyledLinearGradient` above). It is a floor, not spacing: on a
              very short screen the `grow` above collapses to nothing and the
              hero would otherwise sit flush against the ticker's last faded row.
            */}
            <View className="pt-6">
              <Box className="self-start rounded-2xl bg-background p-2.5">
                <StyledImage
                  source={require("@/assets/images/questly.png")}
                  className="h-10 w-10"
                  contentFit="contain"
                  accessibilityLabel="Questly"
                />
              </Box>

              <Heading
                size="5xl"
                bold
                className="mt-4 tracking-tight text-primary-foreground"
              >
                Questly
              </Heading>

              {/*
                The one line that stays Indonesian. The rest of the chrome is
                English — the same split `lib/errorMessages.ts` makes, where
                codes are localised and structure is not.
              */}
              <Text size="md" bold className="mt-1 text-primary-foreground">
                Kamu malas? Jadikan misi aja!
              </Text>

              <Text
                size="sm"
                className="mt-2 leading-relaxed text-primary-foreground/85"
              >
                Quest lokal berbayar yang dilindungi escrow — dana ditahan
                hingga pekerjaan selesai.
              </Text>

              <View className="mt-6 gap-3">
                {/*
                  `Pressable`, not the `Button` adapter: both pills paint a label
                  colour the variant set does not produce (primary on white,
                  white on translucent) — the same reason the wallet card builds
                  its two buttons by hand.
                */}
                <Pressable
                  className="flex-row items-center justify-center gap-2 rounded-full bg-background px-6 py-3.5"
                  onPress={() => router.push("/login")}
                  accessibilityRole="button"
                  accessibilityLabel="Log in"
                >
                  <Ionicons
                    name="log-in-outline"
                    size={18}
                    color={colors.primary}
                  />
                  <Text size="sm" bold className="text-primary">
                    Log In
                  </Text>
                </Pressable>

                <Pressable
                  className="flex-row items-center justify-center gap-2 rounded-full border border-background/35 bg-background/20 px-6 py-3.5"
                  onPress={() => router.push("/register")}
                  accessibilityRole="button"
                  accessibilityLabel="Create an account"
                >
                  <Ionicons
                    name="person-add-outline"
                    size={18}
                    color={colors.background}
                  />
                  <Text
                    size="sm"
                    className="font-semibold text-primary-foreground"
                  >
                    Create Account
                  </Text>
                </Pressable>
              </View>
            </View>
          </View>
        </StyledLinearGradient>
    </Screen>
  );
}

/**
 * The four pillars on a vertical rolling drum.
 *
 * One continuous `activeIndex` SharedValue drives every row: each item computes
 * its wrapped signed distance from the current position on the UI thread and
 * interpolates `translateY`, `opacity` and `scale` from it. The index only ever
 * moves forward, so the wheel never resets — the wrap happens where opacity is
 * already zero.
 *
 * Three rows are visible in the fixed window (previous, active, next), all in
 * the same display type on the same left axis. The icon badge belongs to the
 * active slot and collapses away on its neighbours. Top and bottom gradients
 * fade the entering and exiting words into the white canvas.
 *
 * Tapping a ghosted row rolls the wheel to it and restarts the auto-roll timer.
 * No `Gesture.Pan()` is attached: `GestureHandlerRootView` is not mounted in the
 * root layout, so the wheel is tap-to-spin plus auto-roll only.
 */
function PillarTicker() {
  const { reduced } = useMotionConfig();
  const activeIndex = useSharedValue(0);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  const clearTimer = useCallback(() => {
    if (timer.current !== null) {
      clearInterval(timer.current);
      timer.current = null;
    }
  }, []);

  const rollTo = useCallback(
    (target: number) => {
      activeIndex.set(
        reduced
          ? withTiming(target, {
              duration: REDUCED_ENTER_MS,
              easing: Easing.out(Easing.cubic),
            })
          : withSpring(target, SPRING_TICKER),
      );
    },
    [activeIndex, reduced],
  );

  const advance = useCallback(() => {
    rollTo(Math.round(activeIndex.value) + 1);
  }, [activeIndex, rollTo]);

  const restartTimer = useCallback(() => {
    clearTimer();
    timer.current = setInterval(advance, TICK_MS);
  }, [advance, clearTimer]);

  useEffect(() => {
    restartTimer();
    return clearTimer;
  }, [restartTimer, clearTimer]);

  const jumpTo = useCallback(
    (index: number) => {
      const rounded = Math.round(activeIndex.value);
      const current = ((rounded % PILLAR_COUNT) + PILLAR_COUNT) % PILLAR_COUNT;
      let delta = index - current;
      if (delta > PILLAR_COUNT / 2) delta -= PILLAR_COUNT;
      if (delta < -PILLAR_COUNT / 2) delta += PILLAR_COUNT;

      if (delta !== 0) {
        rollTo(rounded + delta);
      }
      restartTimer();
    },
    [activeIndex, restartTimer, rollTo],
  );

  return (
    <View style={styles.window}>
      {PILLARS.map((pillar, index) => (
        <TickerRow
          key={pillar.title}
          index={index}
          pillar={pillar}
          activeIndex={activeIndex}
          reduced={reduced}
          onPress={() => jumpTo(index)}
        />
      ))}

      {/*
        The edge masks dissolve the entering and exiting words into the white
        canvas. Both stops are `colors.background` with alpha 0 on the inner
        side rather than the CSS keyword `transparent`, because a gradient from
        white to `rgba(0,0,0,0)` interpolates through grey on Android.
      */}
      <View pointerEvents="none" style={styles.maskTop}>
        <StyledLinearGradient
          colors={[colors.background, `${colors.background}00`]}
          start={{ x: 0.5, y: 0 }}
          end={{ x: 0.5, y: 1 }}
          className="h-full w-full"
        />
      </View>
      <View pointerEvents="none" style={styles.maskBottom}>
        <StyledLinearGradient
          colors={[`${colors.background}00`, colors.background]}
          start={{ x: 0.5, y: 0 }}
          end={{ x: 0.5, y: 1 }}
          className="h-full w-full"
        />
      </View>
    </View>
  );
}

/**
 * One pillar on the drum.
 *
 * The row is absolutely positioned in the centre slot and translated by its
 * wrapped offset. All rows keep the same badge width and the same display type,
 * so the words share one left axis even while a neighbour's badge is invisible.
 */
function TickerRow({
  index,
  pillar,
  activeIndex,
  reduced,
  onPress,
}: {
  index: number;
  pillar: Pillar;
  activeIndex: SharedValue<number>;
  reduced: boolean;
  onPress: () => void;
}) {
  const rowStyle = useAnimatedStyle(() => {
    const offset = wrappedOffset(index, activeIndex.value);

    if (reduced) {
      // Reduced Motion keeps the row in the slot and crossfades its opacity
      // instead of rolling it through space.
      return {
        opacity: interpolate(
          offset,
          [-1, 0, 1],
          [0, 1, 0],
          Extrapolation.CLAMP,
        ),
        transform: [{ translateY: 0 }, { scale: 1 }],
      };
    }

    return {
      opacity: interpolate(
        offset,
        [-1.4, -1, 0, 1, 1.4],
        [0, GHOST_OPACITY, 1, GHOST_OPACITY, 0],
        Extrapolation.CLAMP,
      ),
      transform: [
        { translateY: offset * ROW_HEIGHT },
        {
          scale: interpolate(
            offset,
            [-1, 0, 1],
            [NEIGHBOUR_SCALE, 1, NEIGHBOUR_SCALE],
            Extrapolation.CLAMP,
          ),
        },
      ],
    };
  });

  const badgeStyle = useAnimatedStyle(() => {
    const offset = wrappedOffset(index, activeIndex.value);
    const presence = interpolate(
      Math.abs(offset),
      [0, 1],
      [1, 0],
      Extrapolation.CLAMP,
    );

    return {
      opacity: presence,
      transform: [
        {
          scale: reduced
            ? 1
            : interpolate(
                presence,
                [0, 1],
                [ICON_COLLAPSED_SCALE, 1],
                Extrapolation.CLAMP,
              ),
        },
      ],
    };
  });

  return (
    <Animated.View style={[styles.row, rowStyle]}>
      <Pressable
        className="flex-1 flex-row items-center gap-4"
        onPress={onPress}
        accessibilityRole="button"
        accessibilityLabel={`Show ${pillar.title}`}
      >
        <Animated.View style={[styles.badge, badgeStyle]}>
          <Box className="h-full w-full items-center justify-center rounded-xl bg-accent">
            <Ionicons name={pillar.icon} size={26} color={colors.primary} />
          </Box>
        </Animated.View>
        <Heading
          size="4xl"
          bold
          className="tracking-tight text-foreground"
          numberOfLines={1}
        >
          {pillar.title}
        </Heading>
      </Pressable>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  window: {
    width: "100%",
    height: WINDOW_HEIGHT,
    overflow: "hidden",
  },
  row: {
    position: "absolute",
    top: ROW_HEIGHT,
    left: 0,
    right: 0,
    height: ROW_HEIGHT,
    flexDirection: "row",
    alignItems: "center",
  },
  badge: {
    width: 52,
    height: 52,
  },
  maskTop: {
    position: "absolute",
    top: 0,
    left: 0,
    right: 0,
    height: FADE_HEIGHT,
    zIndex: 2,
  },
  maskBottom: {
    position: "absolute",
    bottom: 0,
    left: 0,
    right: 0,
    height: FADE_HEIGHT,
    zIndex: 2,
  },
});
