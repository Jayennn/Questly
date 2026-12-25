import {
  focusManager,
  QueryClient,
  QueryClientProvider,
} from "@tanstack/react-query";
import { useFonts } from "expo-font";
import { Stack, usePathname, useRouter, useSegments } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { useEffect, useRef } from "react";
import { AppState, Platform, type AppStateStatus } from "react-native";

import { AnimatedSplashOverlay } from "@/components/animated-icon";
import { HeroTransitionProvider } from "@/components/motion/hero-transition";
import { GluestackUIProvider } from "@/components/ui/gluestack-ui-provider";
import { ApiError } from "@/lib/api";
import { resetToRoot } from "@/lib/navigation";
import { SessionProvider, useSession } from "@/lib/session-provider";

import "@/global.css";

SplashScreen.preventAutoHideAsync();

/**
 * One client for the whole app.
 *
 * Retry is limited to one attempt: a phone on a flaky network should retry once,
 * but a 4xx will never succeed and retrying it three times only delays the error
 * the user needs to see.
 */
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: (failureCount, error) => {
        if (error instanceof ApiError && error.status < 500) {
          return false;
        }
        return failureCount < 1;
      },
      staleTime: 30_000,
    },
  },
});

/**
 * Routes that exist outside the signed-in app.
 *
 * `(tabs)` is the signed-in area and `/` belongs to it — `app/(tabs)/index.tsx`
 * and a root `app/index.tsx` would both resolve to `/`, and the group would
 * shadow the file. The landing screen therefore lives at `/welcome`, so there is
 * exactly one route per path.
 */
const PUBLIC_ROUTES: Record<string, true> = {
  welcome: true,
  login: true,
  register: true,
  "verify-otp": true,
};

export default function RootLayout() {
  /*
    The display face, bundled rather than installed: `SplineSans-Bold.ttf` is the
    one weight the headings use, and declaring that weight here is what keeps the
    browser from synthesising a second bold over an already-bold face.
  */
  const [fontsLoaded, fontError] = useFonts([
    {
      fontFamily: "SplineSans",
      fontDefinitions: [
        { path: require("@/assets/fonts/SplineSans-Bold.ttf"), weight: 700 },
      ],
    },
  ]);

  /*
    Hold the tree until the face exists. A native `Text` that mounted against
    the missing family keeps its fallback typeface: re-rendering with the same
    `fontFamily` string is not a prop change, so the first screen would stay
    thin while every later screen rendered bold. The splash stays up while this
    returns null, and `AnimatedSplashOverlay` hides it once the tree mounts.
    A load error falls through so a missing asset cannot strand the app.
  */
  if (!fontsLoaded && !fontError) {
    return null;
  }

  return (
    /*
      `light`, not `system`. The app was drawn on white: every screen's surface,
      card and icon colour is the light palette, and the dark tokens exist in
      `global.css` but nothing was designed against them. Following the phone's
      scheme would render a dark surface under light-palette icon colours — the
      notification bell disappearing into its own button, for one.

      Wiring dark properly is a design task, not a migration one: it means a
      theme-aware colour for every `Ionicons` prop, which is 40-odd call sites.
      Until then this states the app's actual appearance instead of leaving it to
      the device.
    */
    <GluestackUIProvider mode="light">
      <QueryClientProvider client={queryClient}>
        <SessionProvider>
          <AnimatedSplashOverlay />
          <AuthGate />
          <HeroTransitionProvider>
            <Stack screenOptions={{ headerShown: false }}>
            <Stack.Screen name="(tabs)" />
            <Stack.Screen name="welcome" />
            <Stack.Screen name="login" />
            <Stack.Screen name="register" />
            <Stack.Screen name="verify-otp" />
            <Stack.Screen name="top-up" />
            <Stack.Screen name="withdraw" />
            <Stack.Screen name="verification" />
            {/*
              The saved payout destinations: the list, the explanation before the
              form, the form, and one account's detail. Four routes rather than
              modals, because adding an account is a task with steps and a detail
              is a page a user returns to from the list.
            */}
            <Stack.Screen name="bank-accounts/index" />
            <Stack.Screen name="bank-accounts/intro" />
            <Stack.Screen name="bank-accounts/new" />
            <Stack.Screen name="bank-accounts/[id]" />
            {/*
              The wallet statement. A pushed screen rather than a tab: the tab bar
              is the quest board, and money that moved is reached from the profile's
              Transaction History row.
            */}
            <Stack.Screen name="statement" />
            {/*
              The caller's own profile, reached from the Profile tab's My Profile
              row. A pushed screen rather than a tab: it is where an account is
              edited and closed, which is a task, not a place to live.
            */}
            <Stack.Screen name="my-profile" />
            <Stack.Screen name="users/[id]" />
            {/*
              The inbox. A pushed screen rather than a tab: the bell in each
              header is the entry point, and a notification is read once and
              acted on, not lived in.
            */}
            <Stack.Screen name="notifications" />
            {/*
              Publishing, and the full-screen map for one quest. Both are pushed
              screens rather than tabs: a form and a map are things you finish,
              not places you return to.
            */}
            <Stack.Screen name="publish" />
            <Stack.Screen name="quest/[id]/route" />
            <Stack.Screen name="quest/[id]/chat" />
            <Stack.Screen
              name="quest/[id]/evidence"
              options={{ animation: "fade" }}
            />
            {/*
              The quest sheet is a transparent modal: the screen that opened it
              stays visible behind the scrim, which is what makes it read as a
              drawer over the map rather than a page of its own.
            */}
            <Stack.Screen
              name="quest/[id]"
              options={{ presentation: "transparentModal", animation: "none" }}
            />
            </Stack>
          </HeroTransitionProvider>
        </SessionProvider>
      </QueryClientProvider>
    </GluestackUIProvider>
  );
}

/**
 * Sends the user to the right stack once the stored session has been read.
 *
 * This lives in the layout rather than in each screen because a redirect decided
 * per screen is a redirect some screen will forget — and the one that forgets
 * shows a signed-out user a screen built for a signed-in one.
 */
function AuthGate() {
  const { status } = useSession();
  const segments = useSegments();
  const pathname = usePathname();
  const router = useRouter();
  const lastPathname = useRef(pathname);

  // Wire React Native's AppState into TanStack Query's focusManager so
  // returning from another app refetches active queries on iOS/Android.
  useEffect(() => {
    if (Platform.OS === "web") {
      return;
    }
    const subscription = AppState.addEventListener(
      "change",
      (next: AppStateStatus) => {
        focusManager.setFocused(next === "active");
      },
    );
    return () => subscription.remove();
  }, []);

  // On native, Stack screens stay mounted underneath, so pressing Back reveals
  // the previous screen without remounting it. Refetch active queries on every
  // route transition while signed in so Back never shows stale state.
  useEffect(() => {
    if (lastPathname.current === pathname) {
      return;
    }
    lastPathname.current = pathname;
    if (status === "signedIn") {
      void queryClient.refetchQueries({ type: "active" });
    }
  }, [pathname, status]);

  useEffect(() => {
    if (status === "loading") {
      return;
    }

    const current = segments[0] ?? "";
    const isPublic = PUBLIC_ROUTES[current] === true;

    if (status === "signedOut" && !isPublic) {
      resetToRoot(router, "/welcome");
    } else if (status === "signedIn" && isPublic) {
      resetToRoot(router, "/(tabs)");
    }
  }, [status, segments, router]);

  return null;
}
