import { Screen, StatusBlock } from "@/components/layout";
import { QuestRouteView } from "@/components/map/quest-route-view";
import { Box } from "@/components/ui/box";
import { Button } from "@/components/ui/button";
import { VStack } from "@/components/ui/vstack";
import { buildExternalMapsUrl, questMapTarget } from "@/lib/map";
import { useQuest } from "@/lib/queries";
import { useCurrentLocation } from "@/lib/use-location";
import { router, useLocalSearchParams } from "expo-router";

/**
 * The full-screen map and route for one quest, inside Questly.
 *
 * A pushed screen rather than an external map: the destination pin, the route
 * line and the distance/ETA card are the app's own UI, and leaving for Google
 * Maps is the secondary action offered at the bottom. That ordering is the
 * product decision — the first way to see where a quest is should not be a
 * third-party app.
 *
 * The screen owns nothing about precision: `QuestRouteView` reads the payload.
 * It only supplies the caller's position and the external-navigation URL.
 */
export default function QuestRouteScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { data: quest, isPending, error } = useQuest(id);
  const { location, locating, notice, locate, dismissNotice } =
    useCurrentLocation();

  const close = () => {
    if (router.canGoBack()) {
      router.back();
    } else {
      router.replace("/explore");
    }
  };

  if (isPending) {
    return (
      <Screen edges={["top", "bottom"]} scroll={false}>
        <StatusBlock variant="loading" label="Loading quest…" />
      </Screen>
    );
  }

  if (error || !quest) {
    return (
      <Screen edges={["top", "bottom"]} scroll={false}>
        <VStack className="flex-1 items-center justify-center gap-4 px-5">
          {error ? (
            <StatusBlock
              variant="error"
              inline
              error={error}
              title="Could not load this quest"
            />
          ) : (
            <StatusBlock
              variant="empty"
              inline
              icon="help-circle-outline"
              title="Quest not found"
              body="This quest could not be loaded."
            />
          )}
          <Box className="w-full max-w-60">
            <Button text="Go back" onPress={close} />
          </Box>
        </VStack>
      </Screen>
    );
  }

  const target = questMapTarget(quest);
  const externalMapsUrl =
    target === null
      ? null
      : buildExternalMapsUrl(
          target.mode === "exact" ? target.point.latitude : target.center.latitude,
          target.mode === "exact" ? target.point.longitude : target.center.longitude,
          quest.title,
        );

  return (
    <QuestRouteView
      quest={quest}
      userLocation={location}
      locating={locating}
      locationNotice={notice}
      onLocate={locate}
      onDismissNotice={dismissNotice}
      onClose={close}
      externalMapsUrl={externalMapsUrl}
    />
  );
}
