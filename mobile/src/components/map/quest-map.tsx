import "leaflet/dist/leaflet.css";
import "./quest-map.css";

import { useCallback, useEffect, useRef, useState } from "react";
import { StyleSheet, View } from "react-native";
import type * as Leaflet from "leaflet";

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
 * The map in a browser: Leaflet over OpenStreetMap raster tiles.
 *
 * Three constraints shape this file:
 *
 * 1. **No native module may be imported here.** `react-native-maps` lives only in
 *    `quest-map.native.tsx`; Metro resolves *this* file for web, so the native
 *    package's `codegenNativeCommands` never enters a web bundle.
 * 2. **No API key.** OSM's tile servers are free for light use, which is what
 *    `expo start --web` and a demo need.
 * 3. **Leaflet touches `window` at import time**, and this app renders on the
 *    server first (`web.output: "server"` in `app.json`). A static import would
 *    break that render, so the library is loaded inside an effect — which only
 *    runs in a browser — and mounted into a plain DOM node this component owns.
 *
 * The camera follows `region` while the user has not taken it, and follows
 * `cameraToken` unconditionally. `cameraGate` in `src/lib/map.ts` holds that
 * decision, so this renderer and the native one cannot drift: a recenter after a
 * pan resolves to the same region the map already had, and only the token can
 * tell the difference.
 */

const TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

interface Mounted {
  L: typeof Leaflet;
  map: Leaflet.Map;
}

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
  style,
}: QuestMapProps) {
  const hostRef = useRef<HTMLElement | null>(null);
  const [mounted, setMounted] = useState<Mounted | null>(null);
  const layerGroup = useRef<Leaflet.LayerGroup | null>(null);

  // The canvas click handler is registered once, so it reads the latest
  // callbacks through a ref rather than closing over the first render's. The ref
  // is written in an effect, not during render: a render must not mutate it.
  const latest = useRef({ onPress, onMarkerPress, onMarkerDragEnd });
  useEffect(() => {
    latest.current = { onPress, onMarkerPress, onMarkerDragEnd };
  }, [onPress, onMarkerPress, onMarkerDragEnd]);

  // The camera gate: written only by effects and gesture callbacks, never during
  // render. It survives re-renders, which is what makes "the user panned" a fact
  // the next automatic move has to respect.
  const gate = useRef<CameraGate>(CAMERA_START);

  useEffect(() => {
    let cancelled = false;
    const node = hostRef.current;
    if (!node) {
      return;
    }

    const host = document.createElement("div");
    host.style.width = "100%";
    host.style.height = "100%";
    node.appendChild(host);

    void (async () => {
      const L = (await import("leaflet")) as unknown as typeof Leaflet;
      if (cancelled) {
        return;
      }
      const map = L.map(host, {
        zoomControl: false,
        // Canvas draws a long route polyline far cheaper than SVG does.
        preferCanvas: true,
      }).setView([region.latitude, region.longitude], 14);

      L.tileLayer(TILE_URL, { maxZoom: 19, attribution: ATTRIBUTION }).addTo(map);

      // A drag or a wheel/touch zoom means the camera is the user's now.
      const notePan = () => {
        gate.current = cameraAfterPan(gate.current);
      };
      map.on("dragstart", notePan);
      map.on("zoomstart", (event: Leaflet.LeafletEvent) => {
        // `fitBounds`/`setView` also emit `zoomstart`; only a gesture counts.
        const original = (event as { originalEvent?: unknown }).originalEvent;
        if (original) {
          notePan();
        }
      });

      map.on("click", (event: Leaflet.LeafletMouseEvent) => {
        latest.current.onPress?.({
          latitude: event.latlng.lat,
          longitude: event.latlng.lng,
        });
      });

      layerGroup.current = L.layerGroup().addTo(map);
      setMounted({ L, map });
    })();

    return () => {
      cancelled = true;
      setMounted((current) => {
        current?.map.remove();
        return null;
      });
      host.remove();
      layerGroup.current = null;
    };
    // Built once, from the region that was current at mount. Everything after
    // that is a prop change, handled below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // One key for the camera, so an identical region does not re-fit on every
  // parent render.
  const cameraKey = regionKey(region);

  useEffect(() => {
    if (!mounted) {
      return;
    }
    const decision = cameraGate(gate.current, cameraToken, cameraKey);
    if (!decision.apply) {
      return;
    }
    gate.current = decision.next;

    mounted.map.fitBounds(
      [
        [
          region.latitude - region.latitudeDelta / 2,
          region.longitude - region.longitudeDelta / 2,
        ],
        [
          region.latitude + region.latitudeDelta / 2,
          region.longitude + region.longitudeDelta / 2,
        ],
      ],
      { padding: [24, 24], animate: true, maxZoom: 17 },
    );
    // `cameraKey` is the camera; `region` is a fresh object each render. The
    // token is read through `cameraGate`, which is what makes a recenter to the
    // same coordinates move the map.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mounted, cameraKey, cameraToken]);

  useEffect(() => {
    if (!mounted || !layerGroup.current) {
      return;
    }
    const { L } = mounted;
    const group = layerGroup.current;
    group.clearLayers();

    for (const circle of circles) {
      if (!isValidCoordinate(circle.center.latitude, circle.center.longitude)) {
        continue;
      }
      L.circle([circle.center.latitude, circle.center.longitude], {
        radius: circle.radiusM,
        color: circle.color ?? AREA_COLOR,
        weight: 1.5,
        fillColor: circle.color ?? AREA_COLOR,
        fillOpacity: 0.12,
      }).addTo(group);
    }

    const route = (polyline ?? []).filter((point) =>
      isValidCoordinate(point.latitude, point.longitude),
    );
    if (route.length > 1) {
      L.polyline(
        route.map((point) => [point.latitude, point.longitude] as [number, number]),
        { color: MARKER_COLOR, weight: 5, lineCap: "round" },
      ).addTo(group);
    }

    for (const marker of markers) {
      if (!isValidCoordinate(marker.point.latitude, marker.point.longitude)) {
        continue;
      }
      const layer = L.marker([marker.point.latitude, marker.point.longitude], {
        icon: L.divIcon({
          className: "questly-pin-wrapper",
          html: pinMarkup(
            marker.label,
            Boolean(marker.selected),
            Boolean(marker.approximate),
            marker.clusterCount,
          ),
          iconSize: [0, 0],
          iconAnchor: [0, 0],
        }),
        draggable: Boolean(marker.draggable) && interactive,
        keyboard: false,
      }).addTo(group);

      if (onMarkerPress) {
        layer.on("click", (event: Leaflet.LeafletMouseEvent) => {
          // Leaflet bubbles a marker click to the map, which would clear the
          // selection the press just made.
          event.originalEvent.stopPropagation();
          latest.current.onMarkerPress?.(marker.id);
        });
      }
      if (marker.draggable) {
        layer.on("dragend", () => {
          const point = layer.getLatLng();
          latest.current.onMarkerDragEnd?.(marker.id, {
            latitude: point.lat,
            longitude: point.lng,
          });
        });
      }
    }

    if (userLocation && isValidCoordinate(userLocation.latitude, userLocation.longitude)) {
      L.circleMarker([userLocation.latitude, userLocation.longitude], {
        radius: 7,
        color: "#ffffff",
        weight: 2,
        fillColor: MARKER_COLOR,
        fillOpacity: 1,
      }).addTo(group);
    }
  }, [mounted, markers, circles, polyline, userLocation, interactive, onMarkerPress]);

  // A callback ref, because `View`'s own ref type is a React Native element and
  // the only thing this file needs is the DOM node beneath it on web.
  const setHost = useCallback((node: unknown) => {
    hostRef.current = (node as HTMLElement | null) ?? null;
  }, []);

  return (
    <View
      ref={setHost}
      style={[styles.container, style]}
      // The map handles its own gestures; without this a drag scrolls the sheet
      // behind it instead of panning.
      pointerEvents={interactive ? "auto" : "none"}
    />
  );
}

/**
 * A pin as markup, because `divIcon` takes HTML.
 *
 * The label is escaped: it is a quest's payout today, but the field is text, and
 * an unescaped `<` would be parsed as an element.
 */
function pinMarkup(
  label: string | undefined,
  selected: boolean,
  approximate: boolean,
  clusterCount?: number,
): string {
  if (clusterCount && clusterCount > 1) {
    const classes = [
      "questly-cluster",
      selected ? "questly-cluster--selected" : "",
    ]
      .filter(Boolean)
      .join(" ");
    return `<div class="${classes}">${escapeHtml(String(clusterCount))}</div>`;
  }
  const classes = [
    "questly-pin",
    approximate ? "questly-pin--approximate" : "",
    selected ? "questly-pin--selected" : "",
  ]
    .filter(Boolean)
    .join(" ");
  const content = label
    ? escapeHtml(label)
    : '<span class="questly-pin__dot"></span>';
  return `<div class="${classes}">${content}</div>`;
}

function escapeHtml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

const styles = StyleSheet.create({
  container: { flex: 1, overflow: "hidden", backgroundColor: "#e8eef5" },
});
