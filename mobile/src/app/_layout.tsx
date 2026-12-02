import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Stack, useRouter, useSegments } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { useEffect } from "react";

import { AnimatedSplashOverlay } from "@/components/animated-icon";
import { ApiError } from "@/lib/api";
import { SessionProvider, useSession } from "@/lib/session-provider";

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
};

export default function RootLayout() {
  return (
    <QueryClientProvider client={queryClient}>
      <SessionProvider>
        <AnimatedSplashOverlay />
        <AuthGate />
        <Stack screenOptions={{ headerShown: false }}>
          <Stack.Screen name="(tabs)" />
          <Stack.Screen name="welcome" />
          <Stack.Screen name="login" />
          <Stack.Screen name="top-up" />
          <Stack.Screen name="withdraw" />
          <Stack.Screen name="verification" />
          {/*
            The wallet statement. A pushed screen rather than a tab: the tab bar
            is the quest board, and money that moved is reached from the profile's
            Transaction History row.
          */}
          <Stack.Screen name="statement" />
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
          {/*
            The quest sheet is a transparent modal: the screen that opened it
            stays visible behind the scrim, which is what makes it read as a
            drawer over the map rather than a page of its own.
          */}
          <Stack.Screen
            name="quest/[id]"
            options={{ presentation: "transparentModal", animation: "fade" }}
          />
        </Stack>
      </SessionProvider>
    </QueryClientProvider>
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
  const router = useRouter();

  useEffect(() => {
    if (status === "loading") {
      return;
    }

    const current = segments[0] ?? "";
    const isPublic = PUBLIC_ROUTES[current] === true;

    if (status === "signedOut" && !isPublic) {
      router.replace("/welcome");
    } else if (status === "signedIn" && isPublic) {
      router.replace("/(tabs)");
    }
  }, [status, segments, router]);

  return null;
}
