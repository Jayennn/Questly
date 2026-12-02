import { QuestRouteView } from "@/components/map/quest-route-view";
import { buildExternalMapsUrl, questMapTarget } from "@/lib/map";
import { useQuest } from "@/lib/queries";
import { useCurrentLocation } from "@/lib/use-location";
import { Ionicons } from "@expo/vector-icons";
import { router, useLocalSearchParams } from "expo-router";
import { ActivityIndicator, Pressable, StyleSheet, Text } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { colors, Fonts } from "@/constants/theme";
import { describeError } from "@/lib/api";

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
  const { location, locating, notice, locate } = useCurrentLocation();

  const close = () => {
    if (router.canGoBack()) {
      router.back();
    } else {
      router.replace("/explore");
    }
  };

  if (isPending) {
    return (
      <SafeAreaView style={styles.centered} edges={["top", "bottom"]}>
        <ActivityIndicator color={colors.primary} />
      </SafeAreaView>
    );
  }

  if (error || !quest) {
    return (
      <SafeAreaView style={styles.centered} edges={["top", "bottom"]}>
        <Ionicons name="alert-circle-outline" size={28} color={colors.error} />
        <Text style={styles.errorText}>
          {error ? describeError(error) : "This quest could not be loaded."}
        </Text>
        <Pressable style={styles.backButton} onPress={close}>
          <Text style={styles.backButtonText}>Go back</Text>
        </Pressable>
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
      onClose={close}
      externalMapsUrl={externalMapsUrl}
    />
  );
}

const styles = StyleSheet.create({
  centered: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    gap: 10,
    padding: 24,
    backgroundColor: colors.background,
  },
  errorText: {
    fontSize: 13,
    textAlign: "center",
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  backButton: {
    marginTop: 6,
    paddingHorizontal: 18,
    paddingVertical: 10,
    borderRadius: 999,
    backgroundColor: colors.primary,
  },
  backButtonText: {
    color: "#ffffff",
    fontSize: 13,
    fontWeight: "700",
    fontFamily: Fonts?.sans,
  },
});
