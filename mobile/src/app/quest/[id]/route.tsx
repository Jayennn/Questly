import { Box } from "@/components/ui/box";
import { Button } from "@/components/ui/button";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { QuestRouteView } from "@/components/map/quest-route-view";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { buildExternalMapsUrl, questMapTarget } from "@/lib/map";
import { useQuest } from "@/lib/queries";
import { useCurrentLocation } from "@/lib/use-location";
import { Ionicons } from "@expo/vector-icons";
import { router, useLocalSearchParams } from "expo-router";
import { ActivityIndicator } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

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
      <SafeAreaView
        className="flex-1 items-center justify-center bg-background p-6"
        edges={["top", "bottom"]}
      >
        <ActivityIndicator color={colors.primary} />
      </SafeAreaView>
    );
  }

  if (error || !quest) {
    return (
      <SafeAreaView
        className="flex-1 items-center justify-center bg-background p-6"
        edges={["top", "bottom"]}
      >
        <VStack space="md" className="items-center">
          <Ionicons name="alert-circle-outline" size={28} color={colors.error} />
          <Text size="sm" className="text-center text-tertiary-foreground">
            {error ? describeError(error) : "This quest could not be loaded."}
          </Text>
          <Box className="mt-1.5 w-full max-w-60">
            <Button text="Go back" onPress={close} />
          </Box>
        </VStack>
      </SafeAreaView>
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
