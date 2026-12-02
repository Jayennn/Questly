import { Fonts, colors } from "@/constants/theme";
import {
  computeMapRegion,
  isValidCoordinate,
  type LatLng,
  type MapRegion,
} from "@/lib/map";
import { Ionicons } from "@expo/vector-icons";
import { useMemo, useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  Text,
  View,
} from "react-native";

import { QuestMap } from "./quest-map";
import type { MapMarker } from "./types";

export interface LocationPickerMapProps {
  /** The chosen point, or `null` before one is chosen. */
  value: LatLng | null;
  onChange: (point: LatLng) => void;
  /** The caller's own fix, used for "use my current location". */
  userLocation: LatLng | null;
  locating?: boolean;
  /**
   * Ask for a fix and place the pin on it. The picker awaits the result, so the
   * pin appears when the fix does rather than on the next render.
   */
  onLocate: () => Promise<LatLng | null>;
  height?: number;
}

/**
 * Pick a quest's coordinates by tapping the map.
 *
 * The pin is the single source of truth: a tap moves it, a drag moves it, and
 * the caller receives the same `{latitude, longitude}` either way. The values
 * are rounded to six decimals here — the precision the backend serializer
 * accepts — so what the form holds is exactly what the request will carry
 * rather than a number the server silently truncates.
 *
 * Before a pin exists the camera sits on the caller's fix (or the campus
 * fallback) but no point is reported: an untouched picker must not claim the
 * user chose a location they never looked at.
 */
export function LocationPickerMap({
  value,
  onChange,
  userLocation,
  locating = false,
  onLocate,
  height = 220,
}: LocationPickerMapProps) {
  // The camera is set once from whatever is known, then left alone: re-centring
  // on every value change would fight the user's pan, since the pin is what
  // moves when they tap.
  const [camera, setCamera] = useState<MapRegion>(() =>
    computeMapRegion(value ? [value] : [], userLocation),
  );

  const markers = useMemo<MapMarker[]>(
    () =>
      value
        ? [{ id: "picked", point: value, label: "Quest here", draggable: true }]
        : [],
    [value],
  );

  const commit = (point: LatLng) => {
    if (!isValidCoordinate(point.latitude, point.longitude)) {
      return;
    }
    onChange({
      latitude: Number(point.latitude.toFixed(6)),
      longitude: Number(point.longitude.toFixed(6)),
    });
  };

  const useCurrent = () => {
    void onLocate().then((point) => {
      if (point) {
        commit(point);
        setCamera((current) => ({ ...current, ...point }));
      }
    });
  };

  return (
    <View style={[styles.container, { height }]}>
      <QuestMap
        region={camera}
        markers={markers}
        userLocation={userLocation}
        onPress={commit}
        onMarkerDragEnd={(_id, point) => commit(point)}
        onRegionChange={setCamera}
      />

      <Pressable
        style={styles.locateButton}
        onPress={useCurrent}
        disabled={locating}
        accessibilityRole="button"
        accessibilityLabel="Use my current location"
      >
        {locating ? (
          <ActivityIndicator size="small" color={colors.primary} />
        ) : (
          <Ionicons name="locate" size={16} color={colors.primary} />
        )}
        <Text style={styles.locateText}>Use current location</Text>
      </Pressable>

      <View style={styles.readout}>
        <Ionicons name="pin" size={13} color={colors.primary} />
        <Text style={styles.readoutText}>
          {value
            ? `${value.latitude.toFixed(6)}, ${value.longitude.toFixed(6)}`
            : "Tap the map to drop the quest pin"}
        </Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    borderRadius: 14,
    overflow: "hidden",
    backgroundColor: "#e8eef5",
    borderWidth: 1,
    borderColor: colors.border,
  },
  locateButton: {
    position: "absolute",
    top: 10,
    right: 10,
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    backgroundColor: "#ffffff",
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 7,
    shadowColor: "#000000",
    shadowOpacity: 0.12,
    shadowRadius: 6,
    shadowOffset: { width: 0, height: 2 },
    elevation: 3,
  },
  locateText: {
    fontSize: 11,
    fontWeight: "600",
    color: colors.primary,
    fontFamily: Fonts?.sans,
  },
  readout: {
    position: "absolute",
    left: 10,
    right: 10,
    bottom: 10,
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    backgroundColor: "rgba(255,255,255,0.94)",
    borderRadius: 10,
    paddingHorizontal: 10,
    paddingVertical: 7,
  },
  readoutText: {
    flex: 1,
    fontSize: 11,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
});
