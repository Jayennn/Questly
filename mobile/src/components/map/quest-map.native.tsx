import { Fonts, colors } from "@/constants/theme";
import { useEffect, useMemo, useRef, useState } from "react";
import { Platform, StyleSheet, Text, View } from "react-native";
import MapView, {
  Circle,
  Marker,
  Polyline,
  PROVIDER_DEFAULT,
  type Region,
} from "react-native-maps";

import {
  CAMERA_START,
  cameraAfterPan,
  cameraGate,
  cameraKey as regionKey,
  isValidCoordinate,
  type CameraGate,
} from "@/lib/map";

import { AREA_COLOR, MARKER_COLOR, type QuestMapProps } from "./types";

/**
 * The map, on iOS and Android, through `react-native-maps`.
 *
 * This file is `.native.tsx` so Metro never bundles it for web: the package's
 * native modules (`codegenNativeCommands`, `AirMap`) do not exist in a browser
 * and importing them unconditionally breaks the web bundle. The web renderer is
 * `quest-map.tsx`, and both are written against `types.ts`.
 *
 * The camera is driven with `initialRegion` plus `animateToRegion` rather than a
 * controlled `region` prop. A controlled region re-applies on every render, so
 * each pan would be snapped back mid-gesture; here the camera moves only when
 * the parent asks it to, and a user's own pan is reported back instead of
 * overwritten.
 *
 * When it moves is `cameraGate` in `src/lib/map.ts` — the same function the web
 * renderer uses. `initialRegion` is only the first frame; a fix that arrives
 * after mount is applied by the effect, and a recenter to the coordinates the
 * map already shows is applied because the parent bumped `cameraToken`.
 */
export function QuestMap({
  region,
  cameraToken = 0,
  markers = [],
  circles = [],
  polyline,
  userLocation,
  interactive = true,
  onPress,
  onMarkerPress,
  onMarkerDragEnd,
  onRegionChange,
  style,
}: QuestMapProps) {
  const mapRef = useRef<MapView | null>(null);
  // Captured once: `initialRegion` is only read on the first mount, and a ref
  // read during render is what the compiler forbids.
  const [initialRegion] = useState(region);

  // Only the values matter: the parent rebuilds the object on every render, and
  // animating to an identical camera on each one would make the map twitch.
  const cameraKey = regionKey(region);

  // Written by the gesture callback and the camera effect, never during render.
  const gate = useRef<CameraGate>(CAMERA_START);

  useEffect(() => {
    const decision = cameraGate(gate.current, cameraToken, cameraKey);
    if (!decision.apply) {
      return;
    }
    gate.current = decision.next;

    const target = cameraKey.split(":").map(Number);
    mapRef.current?.animateToRegion(
      {
        latitude: target[0],
        longitude: target[1],
        latitudeDelta: target[2],
        longitudeDelta: target[3],
      },
      320,
    );
    // `cameraKey` is the whole camera and `cameraToken` the explicit command;
    // the region object is not a dependency on purpose.
  }, [cameraKey, cameraToken]);

  const routeCoordinates = useMemo(
    () =>
      (polyline ?? []).filter((point) =>
        isValidCoordinate(point.latitude, point.longitude),
      ),
    [polyline],
  );

  return (
    <MapView
      ref={mapRef}
      style={[styles.map, style]}
      initialRegion={initialRegion}
      provider={PROVIDER_DEFAULT}
      // Apple Maps on iOS needs no key; Android's Google renderer does, which is
      // why the app is usable on web and iOS without one. See mobile/AGENTS.md.
      showsUserLocation={false}
      showsMyLocationButton={false}
      toolbarEnabled={false}
      rotateEnabled={false}
      pitchEnabled={false}
      scrollEnabled={interactive}
      zoomEnabled={interactive}
      // `onPanDrag` is the gesture, not a camera move: it is what tells the gate
      // the user has taken the map, so a later region change must not yank it.
      onPanDrag={
        interactive
          ? () => {
              gate.current = cameraAfterPan(gate.current);
            }
          : undefined
      }
      onPress={
        interactive && onPress
          ? (event) => {
              const { latitude, longitude } = event.nativeEvent.coordinate;
              onPress({ latitude, longitude });
            }
          : undefined
      }
      onRegionChangeComplete={(next: Region, details?: { isGesture?: boolean }) => {
        // `isGesture` is Google Maps only, so it is read as a tri-state:
        // `true` is the user, `false` is our own `animateToRegion`, and
        // `undefined` (Apple Maps) says nothing — `onPanDrag` already covered
        // that case. Guessing from the region's values instead would misfire on
        // the first layout and set follow=false for no reason.
        if (details?.isGesture === true) {
          gate.current = cameraAfterPan(gate.current);
        }
        onRegionChange?.({
          latitude: next.latitude,
          longitude: next.longitude,
          latitudeDelta: next.latitudeDelta,
          longitudeDelta: next.longitudeDelta,
        });
      }}
    >
      {circles.map((circle) => (
        <Circle
          key={circle.id}
          center={circle.center}
          radius={circle.radiusM}
          strokeColor={circle.color ?? AREA_COLOR}
          strokeWidth={1.5}
          fillColor={`${circle.color ?? AREA_COLOR}22`}
        />
      ))}

      {routeCoordinates.length > 1 ? (
        <Polyline
          coordinates={routeCoordinates}
          strokeColor={MARKER_COLOR}
          strokeWidth={5}
        />
      ) : null}

      {markers.map((marker) => (
        <Marker
          key={marker.id}
          coordinate={marker.point}
          // The pin is anchored at its point, so the tip sits on the coordinate
          // instead of the badge's centre floating over it.
          anchor={{ x: 0.5, y: 1 }}
          draggable={Boolean(marker.draggable) && interactive}
          onDragEnd={
            marker.draggable && onMarkerDragEnd
              ? (event) => {
                  const { latitude, longitude } = event.nativeEvent.coordinate;
                  onMarkerDragEnd(marker.id, { latitude, longitude });
                }
              : undefined
          }
          onPress={
            onMarkerPress
              ? (event) => {
                  // Without this, the marker press also reaches the canvas and
                  // the selection is cleared immediately after being set.
                  event.stopPropagation();
                  onMarkerPress(marker.id);
                }
              : undefined
          }
        >
          <View
            style={
              marker.clusterCount && marker.clusterCount > 1
                ? [styles.cluster, marker.selected && styles.clusterSelected]
                : [
                    styles.pin,
                    marker.approximate && styles.pinApproximate,
                    marker.selected && styles.pinSelected,
                  ]
            }
          >
            {marker.clusterCount && marker.clusterCount > 1 ? (
              <Text numberOfLines={1} style={styles.clusterText}>
                {marker.clusterCount}
              </Text>
            ) : marker.label ? (
              <Text
                numberOfLines={1}
                style={[
                  styles.pinText,
                  marker.approximate && styles.pinTextApproximate,
                  marker.selected && styles.pinTextSelected,
                ]}
              >
                {marker.label}
              </Text>
            ) : (
              <View
                style={[
                  styles.pinDot,
                  marker.approximate && styles.pinDotApproximate,
                ]}
              />
            )}
          </View>
        </Marker>
      ))}

      {userLocation &&
      isValidCoordinate(userLocation.latitude, userLocation.longitude) ? (
        <Marker
          coordinate={userLocation}
          anchor={{ x: 0.5, y: 0.5 }}
          zIndex={1000}
          flat
        >
          <View style={styles.youHalo}>
            <View style={styles.you} />
          </View>
        </Marker>
      ) : null}
    </MapView>
  );
}

const styles = StyleSheet.create({
  map: { flex: 1, backgroundColor: "#e8eef5" },
  pin: {
    minWidth: 34,
    paddingHorizontal: 8,
    paddingVertical: 5,
    borderRadius: 999,
    backgroundColor: MARKER_COLOR,
    borderWidth: 2,
    borderColor: "#ffffff",
    alignItems: "center",
    justifyContent: "center",
  },
  pinApproximate: {
    backgroundColor: "#ffffff",
    borderColor: MARKER_COLOR,
    borderStyle: Platform.OS === "ios" ? "dashed" : "solid",
  },
  pinSelected: {
    backgroundColor: colors.primaryDark,
    transform: [{ scale: 1.12 }],
  },
  pinText: {
    color: "#ffffff",
    fontSize: 11,
    fontWeight: "700",
    fontFamily: Fonts?.sans,
  },
  pinTextApproximate: { color: MARKER_COLOR },
  pinTextSelected: { color: "#ffffff" },
  pinDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: "#ffffff",
  },
  pinDotApproximate: { backgroundColor: MARKER_COLOR },
  cluster: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: MARKER_COLOR,
    borderWidth: 3,
    borderColor: colors.background,
    alignItems: "center",
    justifyContent: "center",
    shadowColor: colors.textPrimary,
    shadowOpacity: 0.25,
    shadowRadius: 6,
    shadowOffset: { width: 0, height: 2 },
    elevation: 4,
  },
  clusterSelected: {
    transform: [{ scale: 1.1 }],
  },
  clusterText: {
    color: colors.background,
    fontSize: 13,
    fontWeight: "800",
  },
  youHalo: {
    width: 24,
    height: 24,
    borderRadius: 12,
    backgroundColor: "rgba(5,109,255,0.18)",
    alignItems: "center",
    justifyContent: "center",
  },
  you: {
    width: 12,
    height: 12,
    borderRadius: 6,
    backgroundColor: MARKER_COLOR,
    borderWidth: 2,
    borderColor: "#ffffff",
  },
});
