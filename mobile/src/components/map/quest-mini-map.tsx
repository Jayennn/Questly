import { colors } from "@/constants/theme";
import { questMapTarget } from "@/lib/map";
import type { Quest } from "@/lib/types";
import { Ionicons } from "@expo/vector-icons";
import { useMemo } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { QuestMap } from "./quest-map";

export interface QuestMiniMapProps {
  quest: Quest;
  onOpen: () => void;
  height?: number;
}

/**
 * The quest's location, as a preview inside the detail sheet.
 *
 * Read-only on purpose: the sheet is for reading a quest, and a map that panned
 * inside a scrolling drawer would eat the scroll gesture. The single tap target
 * is the preview itself, which opens the full-screen route view where panning
 * belongs.
 *
 * Precision comes from the payload — an exact pin for the Quest Giver and the
 * accepted Adventurer, the published centre plus its ring for everyone else.
 */
export function QuestMiniMap({ quest, onOpen, height = 132 }: QuestMiniMapProps) {
  const target = useMemo(() => questMapTarget(quest), [quest]);

  if (target === null) {
    return null;
  }

  const point = target.mode === "exact" ? target.point : target.center;
  // A tight frame around the point: the preview is a hint, not a journey.
  const delta = target.mode === "area" ? (target.radiusM * 3) / 111_320 : 0.004;

  return (
    <Pressable
      onPress={onOpen}
      accessibilityRole="button"
      accessibilityLabel="View the quest location and route"
      style={styles.wrapper}
    >
      <View style={{ height }} pointerEvents="none">
        <QuestMap
          interactive={false}
          region={{
            ...point,
            latitudeDelta: delta,
            longitudeDelta: delta,
          }}
          markers={[
            {
              id: "quest",
              point,
              approximate: target.mode === "area",
            },
          ]}
          circles={
            target.mode === "area"
              ? [
                  {
                    id: "quest-radius",
                    center: target.center,
                    radiusM: target.radiusM,
                  },
                ]
              : []
          }
        />
      </View>

      <View style={styles.overlay}>
        <View style={styles.badge}>
          <Ionicons name="navigate" size={13} color="#ffffff" />
          <Text style={styles.badgeText}>View Map &amp; Route</Text>
        </View>
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  wrapper: {
    borderRadius: 12,
    overflow: "hidden",
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: "#e8eef5",
  },
  overlay: {
    position: "absolute",
    left: 0,
    right: 0,
    bottom: 0,
    padding: 8,
    alignItems: "flex-end",
  },
  badge: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    backgroundColor: colors.primary,
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 7,
  },
  badgeText: {
    color: "#ffffff",
    fontSize: 12,
    fontWeight: "700",
  },
});
