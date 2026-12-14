import { Fonts, colors } from "@/constants/theme";
import {
  computeMapRegion,
  isValidCoordinate,
  pickerPlacement,
  type LatLng,
  type MapRegion,
} from "@/lib/map";
import { Ionicons } from "@expo/vector-icons";
import { useEffect, useMemo, useRef, useState } from "react";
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
  /** Why the last attempt produced no fix, if it produced none. */
  locationNotice?: string | null;
  /** Hide the notice until the next attempt. */
  onDismissNotice?: () => void;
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
 * fallback). The fix usually arrives *after* this mounts, so it is applied by an
 * effect rather than read once in `useState`: a picker that stayed on campus
 * while the user stood in Banjarmasin was the bug this replaced. An untouched
 * picker adopts the fix as its pin — that is the location the user would have
 * tapped anyway — but the moment they tap or drag, their point wins for good.
 */
export function LocationPickerMap({
  value,
  onChange,
  userLocation,
  locating = false,
  onLocate,
  locationNotice = null,
  onDismissNotice,
  height = 220,
}: LocationPickerMapProps) {
  // The camera follows `cameraToken`, not `value`: re-centring on every pin move
  // would fight the user's pan, since the pin is what moves when they tap.
  const [camera, setCamera] = useState<MapRegion>(() =>
    computeMapRegion(value ? [value] : [], userLocation),
  );
  const [cameraToken, setCameraToken] = useState(0);

  // The user has taken the pin. Set on a tap or a drag, and never cleared: an
  // automatic placement must not overwrite a location they chose.
  const touched = useRef(false);
  const autoPlacedFor = useRef<string | null>(null);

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

  // The first real fix, adopted as the pin — once per fix, and only while the
  // user has not chosen a point themselves. `pickerPlacement` is the decision;
  // this effect only carries it out, so the rule is unit-tested rather than
  // buried in a component.
  useEffect(() => {
    const placement = pickerPlacement(value, userLocation, touched.current);
    if (!placement.auto || !placement.point) {
      return;
    }
    const key = `${placement.point.latitude}:${placement.point.longitude}`;
    if (autoPlacedFor.current === key) {
      return;
    }
    autoPlacedFor.current = key;
    setCamera(computeMapRegion([placement.point], placement.point));
    setCameraToken((token) => token + 1);
    commit(placement.point);
    // `commit` is stable in behaviour and the guard refs make this idempotent.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [userLocation, value]);

  const useCurrent = () => {
    void onLocate().then((point) => {
      if (point) {
        commit(point);
        setCamera((current) => ({ ...current, ...point }));
        setCameraToken((token) => token + 1);
      }
    });
  };

  return (
    <View style={[styles.container, { height }]}>
      <QuestMap
        region={camera}
        cameraToken={cameraToken}
        markers={markers}
        userLocation={userLocation}
        onPress={(point) => {
          touched.current = true;
          commit(point);
        }}
        onMarkerDragEnd={(_id, point) => {
          touched.current = true;
          commit(point);
        }}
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

      {locationNotice ? (
        <View style={styles.notice}>
          <Ionicons name="information-circle" size={13} color="#ffffff" />
          <Text style={styles.noticeText}>{locationNotice}</Text>
          {onDismissNotice ? (
            <Pressable
              onPress={onDismissNotice}
              hitSlop={6}
              accessibilityRole="button"
              accessibilityLabel="Dismiss the location notice"
            >
              <Ionicons name="close" size={12} color="#ffffff" />
            </Pressable>
          ) : null}
        </View>
      ) : null}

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
  // Below the locate button, so it never covers the control that retries.
  notice: {
    position: "absolute",
    top: 52,
    left: 10,
    right: 10,
    flexDirection: "row",
    alignItems: "center",
    gap: 5,
    backgroundColor: "rgba(30,30,30,0.82)",
    borderRadius: 999,
    paddingHorizontal: 9,
    paddingVertical: 5,
  },
  noticeText: {
    flex: 1,
    color: "#ffffff",
    fontSize: 10,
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
