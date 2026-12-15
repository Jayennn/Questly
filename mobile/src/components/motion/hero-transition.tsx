import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ComponentRef,
  type ReactNode,
  type RefObject,
} from "react";
import { Dimensions, View } from "react-native";
import Animated, {
  Easing,
  useAnimatedStyle,
  useSharedValue,
  withDelay,
  withTiming,
} from "react-native-reanimated";

import { Box } from "@/components/ui/box";
import { StyledImage } from "@/components/ui/interop";
import { Text } from "@/components/ui/text";
import { HERO_EXPAND_MS, useMotionConfig } from "@/lib/motion";

/**
 * A measured replacement for native shared-element transitions.
 *
 * Reanimated 4.7.1 has `sharedTransitionTag` in its TypeScript surface, but the
 * implementation is behind `ENABLE_SHARED_ELEMENT_TRANSITIONS`; the public
 * Shared Element Transitions API shipped in 4.8.0. Using it here would compile
 * and do nothing — or, worse, depend on a flag that Expo Go does not set.
 *
 * So the tap is measured instead. `useHeroSource()` records the pressed view's
 * window bounds, `startHero()` records where the destination hero should land,
 * and a root-level overlay expands between the two. Navigation happens
 * immediately; the overlay simply covers the seam while the new screen mounts.
 * Under Reduced Motion the measurement is skipped and navigation is instant.
 */

type HeroKind = "card" | "avatar";

export interface HeroMeta {
  kind: HeroKind;
  /** Card overlay copy. */
  title?: string;
  /** Avatar overlay image, when the account has one. */
  photoUrl?: string | null;
  /** Avatar overlay letter, when it does not. */
  initial?: string;
}

export interface HeroOrigin extends HeroMeta {
  x: number;
  y: number;
  width: number;
  height: number;
}

interface HeroTarget {
  x: number;
  y: number;
  width: number;
  height: number;
  radius: number;
}

interface HeroState extends HeroOrigin {
  target: HeroTarget;
}

interface HeroContextValue {
  startHero: (origin: HeroOrigin, navigate: () => void) => void;
}

const HeroContext = createContext<HeroContextValue | null>(null);

/** What `measureInWindow` needs from a ref; both RN and RN-web views have it. */
type Measurable = {
  measureInWindow?: (
    callback: (x: number, y: number, width: number, height: number) => void,
  ) => void;
};

/**
 * Measure `ref`, then expand the overlay while navigating.
 *
 * Returns the ref to attach to the tapped view and `openHero` to call from its
 * press handler. A view that cannot be measured — web SSR, a collapsed Android
 * view, a missing ref — navigates immediately rather than delaying the tap.
 */
export function useHeroSource() {
  const ref = useRef<ComponentRef<typeof View>>(null);
  const { startHero } = useHeroTransition();

  const openHero = useCallback(
    (meta: HeroMeta, navigate: () => void) => {
      const node = ref.current as unknown as Measurable | null;
      if (!node?.measureInWindow) {
        navigate();
        return;
      }
      node.measureInWindow((x, y, width, height) => {
        if (width <= 0 || height <= 0) {
          navigate();
          return;
        }
        startHero({ ...meta, x, y, width, height }, navigate);
      });
    },
    [startHero],
  );

  return { ref: ref as RefObject<ComponentRef<typeof View> | null>, openHero };
}

export function useHeroTransition(): HeroContextValue {
  const context = useContext(HeroContext);
  if (!context) {
    throw new Error("useHeroTransition must be used inside a HeroTransitionProvider");
  }
  return context;
}

/**
 * Mount once, above the navigator. The overlay is a sibling after `children`,
 * so it sits over whichever screen is current while the transition plays.
 */
export function HeroTransitionProvider({ children }: { children: ReactNode }) {
  const { reduced } = useMotionConfig();
  const [hero, setHero] = useState<HeroState | null>(null);

  const x = useSharedValue(0);
  const y = useSharedValue(0);
  const width = useSharedValue(0);
  const height = useSharedValue(0);
  const radius = useSharedValue(0);
  const opacity = useSharedValue(0);

  const startHero = useCallback(
    (origin: HeroOrigin, navigate: () => void) => {
      if (reduced) {
        navigate();
        return;
      }

      const window = Dimensions.get("window");
      const target: HeroTarget =
        origin.kind === "avatar"
          ? {
              x: window.width / 2 - 56,
              y: Math.max(72, window.height * 0.08),
              width: 112,
              height: 112,
              radius: 56,
            }
          : {
              x: 12,
              y: Math.max(64, window.height * 0.07),
              width: window.width - 24,
              height: Math.min(window.height * 0.6, window.height - 140),
              radius: 24,
            };

      setHero({ ...origin, target });
      navigate();
    },
    [reduced],
  );

  useEffect(() => {
    if (!hero) {
      return;
    }

    x.value = hero.x;
    y.value = hero.y;
    width.value = hero.width;
    height.value = hero.height;
    radius.value = hero.kind === "avatar" ? hero.width / 2 : 16;
    opacity.value = 1;

    const frame = requestAnimationFrame(() => {
      const timing = {
        duration: HERO_EXPAND_MS,
        easing: Easing.out(Easing.cubic),
      };
      x.value = withTiming(hero.target.x, timing);
      y.value = withTiming(hero.target.y, timing);
      width.value = withTiming(hero.target.width, timing);
      height.value = withTiming(hero.target.height, timing);
      radius.value = withTiming(hero.target.radius, timing);
      opacity.value = withDelay(
        HERO_EXPAND_MS - 90,
        withTiming(0, { duration: 80, easing: Easing.in(Easing.quad) }),
      );
    });

    const clear = setTimeout(() => setHero(null), HERO_EXPAND_MS + 40);

    return () => {
      cancelAnimationFrame(frame);
      clearTimeout(clear);
    };
  }, [hero, x, y, width, height, radius, opacity]);

  const overlayStyle = useAnimatedStyle(() => ({
    position: "absolute",
    left: x.value,
    top: y.value,
    width: width.value,
    height: height.value,
    borderRadius: radius.value,
    opacity: opacity.value,
    overflow: "hidden",
    zIndex: 1000,
    elevation: 1000,
  }));

  const value = useMemo(() => ({ startHero }), [startHero]);

  return (
    <HeroContext.Provider value={value}>
      <View style={{ flex: 1 }}>
        {children}
        {hero ? (
          <Animated.View pointerEvents="none" style={overlayStyle}>
            {hero.kind === "avatar" ? (
              <Box className="h-full w-full items-center justify-center overflow-hidden rounded-full border-2 border-primary bg-primary">
                {hero.photoUrl ? (
                  <StyledImage
                    source={{ uri: hero.photoUrl }}
                    className="h-full w-full"
                    contentFit="cover"
                  />
                ) : (
                  <Text className="text-3xl font-bold text-primary-foreground">
                    {hero.initial ?? "?"}
                  </Text>
                )}
              </Box>
            ) : (
              <Box className="h-full w-full justify-center overflow-hidden rounded-2xl border border-border bg-card p-4">
                <Text
                  size="lg"
                  bold
                  className="leading-snug tracking-tight text-foreground"
                  numberOfLines={2}
                >
                  {hero.title ?? ""}
                </Text>
              </Box>
            )}
          </Animated.View>
        ) : null}
      </View>
    </HeroContext.Provider>
  );
}
