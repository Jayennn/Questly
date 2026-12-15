import { colors } from "@/constants/theme";
import { useEffect, useMemo, useRef, useState } from "react";
import { StyleSheet, View } from "react-native";
import { WebView, type WebViewMessageEvent } from "react-native-webview";

import {
  CAMERA_START,
  cameraAfterPan,
  cameraGate,
  cameraKey as regionKey,
  isValidCoordinate,
  type CameraGate,
  type LatLng,
  type MapRegion,
} from "@/lib/map";

import { AREA_COLOR, MARKER_COLOR, type QuestMapProps } from "./types";

/**
 * The map on Android: Leaflet over OpenStreetMap raster tiles inside a WebView.
 *
 * `react-native-maps` on Android requires a Google Maps SDK API key in
 * `AndroidManifest.xml` and crashes at mount (`IllegalStateException: API key
 * not found`) without one. Metro resolves `.android.tsx` ahead of `.native.tsx`,
 * so Android gets this zero-key OSM renderer while iOS keeps Apple Maps in
 * `quest-map.native.tsx` and web keeps `quest-map.tsx`.
 */

const TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';

type BridgeMessage =
  | { type: "ready" }
  | { type: "pan" }
  | { type: "press"; point: LatLng }
  | { type: "markerPress"; id: string }
  | { type: "markerDragEnd"; id: string; point: LatLng }
  | { type: "region"; region: MapRegion };

function buildHtml(initial: MapRegion, interactive: boolean): string {
  const initialJson = JSON.stringify({
    lat: initial.latitude,
    lng: initial.longitude,
    latDelta: initial.latitudeDelta,
    lngDelta: initial.longitudeDelta,
    interactive,
    tileUrl: TILE_URL,
    attribution: ATTRIBUTION,
    markerColor: MARKER_COLOR,
    areaColor: AREA_COLOR,
  });

  return `<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
<style>
  html, body, #map {
    width: 100%;
    height: 100%;
    margin: 0;
    padding: 0;
    background: #e8eef5;
    overflow: hidden;
    -webkit-tap-highlight-color: transparent;
  }
  .questly-pin-wrapper {
    background: transparent;
    border: 0;
  }
  .questly-pin {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 34px;
    padding: 5px 8px;
    border-radius: 999px;
    background: ${MARKER_COLOR};
    border: 2px solid #ffffff;
    box-shadow: 0 2px 6px rgba(0, 0, 0, 0.25);
    color: #ffffff;
    font: 700 11px/1 system-ui, -apple-system, sans-serif;
    white-space: nowrap;
    /* Float the badge cleanly above the pin point so it never covers the user's blue dot. */
    transform: translate(-50%, calc(-100% - 14px));
  }
  .questly-pin::after {
    content: "";
    position: absolute;
    left: 50%;
    bottom: -6px;
    width: 8px;
    height: 8px;
    background: inherit;
    border-right: 2px solid #ffffff;
    border-bottom: 2px solid #ffffff;
    transform: translateX(-50%) rotate(45deg);
  }
  .questly-pin--approximate {
    background: #ffffff;
    border-color: ${MARKER_COLOR};
    border-style: dashed;
    color: ${MARKER_COLOR};
  }
  .questly-pin--selected {
    background: #045ede;
    transform: translate(-50%, calc(-100% - 14px)) scale(1.08);
  }
  .questly-pin--approximate.questly-pin--selected {
    background: #f0f6ff;
  }
  .questly-pin__dot {
    width: 8px;
    height: 8px;
    border-radius: 4px;
    background: currentcolor;
  }
  .questly-cluster {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 40px;
    height: 40px;
    border-radius: 999px;
    background: ${colors.primary};
    border: 3px solid ${colors.background};
    box-shadow: 0 0 0 4px rgba(5, 109, 255, 0.22), 0 3px 8px rgba(0, 0, 0, 0.25);
    color: ${colors.background};
    font: 800 13px/1 system-ui, sans-serif;
    transform: translate(-50%, -50%);
    transition: transform 120ms ease-out;
  }
  .questly-cluster--selected {
    transform: translate(-50%, -50%) scale(1.1);
  }
  .questly-you-halo {
    width: 24px;
    height: 24px;
    border-radius: 12px;
    background: rgba(5, 109, 255, 0.18);
    display: flex;
    align-items: center;
    justify-content: center;
    transform: translate(-50%, -50%);
  }
  .questly-you {
    width: 12px;
    height: 12px;
    border-radius: 6px;
    background: ${MARKER_COLOR};
    border: 2px solid #ffffff;
  }
</style>
</head>
<body>
<div id="map"></div>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
(function() {
  var cfg = ${initialJson};
  var isInteractive = cfg.interactive;

  function send(payload) {
    if (window.ReactNativeWebView && window.ReactNativeWebView.postMessage) {
      window.ReactNativeWebView.postMessage(JSON.stringify(payload));
    }
  }

  function escapeHtml(text) {
    return String(text)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function init() {
    if (typeof L === "undefined") {
      setTimeout(init, 60);
      return;
    }

    var map = L.map("map", {
      zoomControl: false,
      preferCanvas: true,
      dragging: isInteractive,
      touchZoom: isInteractive,
      doubleClickZoom: isInteractive,
      scrollWheelZoom: isInteractive,
      boxZoom: isInteractive,
      keyboard: false,
    }).setView([cfg.lat, cfg.lng], 14);

    L.tileLayer(cfg.tileUrl, {
      maxZoom: 19,
      attribution: cfg.attribution,
    }).addTo(map);

    map.fitBounds([
      [cfg.lat - cfg.latDelta / 2, cfg.lng - cfg.lngDelta / 2],
      [cfg.lat + cfg.latDelta / 2, cfg.lng + cfg.lngDelta / 2],
    ], { animate: false });

    var layerGroup = L.layerGroup().addTo(map);

    map.on("dragstart", function() {
      send({ type: "pan" });
    });

    map.on("zoomstart", function(ev) {
      if (ev && ev.originalEvent) {
        send({ type: "pan" });
      }
    });

    map.on("moveend", function() {
      var bounds = map.getBounds();
      var center = map.getCenter();
      send({
        type: "region",
        region: {
          latitude: center.lat,
          longitude: center.lng,
          latitudeDelta: Math.abs(bounds.getNorth() - bounds.getSouth()),
          longitudeDelta: Math.abs(bounds.getEast() - bounds.getWest()),
        },
      });
    });

    map.on("click", function(ev) {
      if (!isInteractive) return;
      send({
        type: "press",
        point: { latitude: ev.latlng.lat, longitude: ev.latlng.lng },
      });
    });

    window.__questlySetInteractive = function(nextInteractive) {
      isInteractive = Boolean(nextInteractive);
      if (isInteractive) {
        map.dragging.enable();
        map.touchZoom.enable();
        map.doubleClickZoom.enable();
      } else {
        map.dragging.disable();
        map.touchZoom.disable();
        map.doubleClickZoom.disable();
      }
    };

    window.__questlySetCamera = function(r) {
      map.fitBounds([
        [r.latitude - r.latitudeDelta / 2, r.longitude - r.longitudeDelta / 2],
        [r.latitude + r.latitudeDelta / 2, r.longitude + r.longitudeDelta / 2],
      ], { animate: true, duration: 0.32 });
    };

    window.__questlySetOverlays = function(state) {
      layerGroup.clearLayers();

      (state.circles || []).forEach(function(c) {
        var color = c.color || cfg.areaColor;
        L.circle([c.center.latitude, c.center.longitude], {
          radius: c.radiusM,
          color: color,
          weight: 1.5,
          fillColor: color,
          fillOpacity: 0.14,
          interactive: false,
        }).addTo(layerGroup);
      });

      if (state.polyline && state.polyline.length > 1) {
        L.polyline(
          state.polyline.map(function(p) { return [p.latitude, p.longitude]; }),
          { color: cfg.markerColor, weight: 5, opacity: 0.9, interactive: false }
        ).addTo(layerGroup);
      }

      (state.markers || []).forEach(function(m) {
        var html;
        if (m.clusterCount && m.clusterCount > 1) {
          var clusterCls = ["questly-cluster"];
          if (m.selected) clusterCls.push("questly-cluster--selected");
          html = '<div class="' + clusterCls.join(" ") + '">' + escapeHtml(String(m.clusterCount)) + "</div>";
        } else {
          var classes = ["questly-pin"];
          if (m.approximate) classes.push("questly-pin--approximate");
          if (m.selected) classes.push("questly-pin--selected");
          var inner = m.label
            ? escapeHtml(m.label)
            : '<span class="questly-pin__dot"></span>';
          html = '<div class="' + classes.join(" ") + '">' + inner + "</div>";
        }
        var icon = L.divIcon({
          className: "questly-pin-wrapper",
          html: html,
          iconSize: [0, 0],
          iconAnchor: [0, 0],
        });
        var marker = L.marker([m.point.latitude, m.point.longitude], {
          icon: icon,
          draggable: Boolean(m.draggable) && isInteractive,
          zIndexOffset: m.selected ? 500 : 0,
        }).addTo(layerGroup);

        marker.on("click", function(ev) {
          if (ev && ev.originalEvent && ev.originalEvent.stopPropagation) {
            ev.originalEvent.stopPropagation();
          }
          L.DomEvent.stopPropagation(ev);
          send({ type: "markerPress", id: m.id });
        });

        if (m.draggable) {
          marker.on("dragend", function() {
            var pos = marker.getLatLng();
            send({
              type: "markerDragEnd",
              id: m.id,
              point: { latitude: pos.lat, longitude: pos.lng },
            });
          });
        }
      });

      if (state.userLocation) {
        var youIcon = L.divIcon({
          className: "questly-pin-wrapper",
          html: '<div class="questly-you-halo"><div class="questly-you"></div></div>',
          iconSize: [0, 0],
          iconAnchor: [0, 0],
        });
        L.marker([state.userLocation.latitude, state.userLocation.longitude], {
          icon: youIcon,
          interactive: false,
          zIndexOffset: 1000,
        }).addTo(layerGroup);
      }
    };

    send({ type: "ready" });
  }

  init();
})();
</script>
</body>
</html>`;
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
  onRegionChange,
  style,
}: QuestMapProps) {
  const webViewRef = useRef<WebView<unknown> | null>(null);
  const [ready, setReady] = useState(false);
  const [initialHtml] = useState(() => buildHtml(region, interactive));

  const latest = useRef({
    onPress,
    onMarkerPress,
    onMarkerDragEnd,
    onRegionChange,
  });
  useEffect(() => {
    latest.current = {
      onPress,
      onMarkerPress,
      onMarkerDragEnd,
      onRegionChange,
    };
  }, [onPress, onMarkerPress, onMarkerDragEnd, onRegionChange]);

  const cameraKey = regionKey(region);
  const gate = useRef<CameraGate>(CAMERA_START);

  useEffect(() => {
    if (!ready) {
      return;
    }
    const decision = cameraGate(gate.current, cameraToken, cameraKey);
    if (!decision.apply) {
      return;
    }
    gate.current = decision.next;

    const target = cameraKey.split(":").map(Number);
    const payload = JSON.stringify({
      latitude: target[0],
      longitude: target[1],
      latitudeDelta: target[2],
      longitudeDelta: target[3],
    });
    webViewRef.current?.injectJavaScript(
      `window.__questlySetCamera && window.__questlySetCamera(${payload}); true;`,
    );
  }, [ready, cameraKey, cameraToken]);

  useEffect(() => {
    if (!ready) {
      return;
    }
    webViewRef.current?.injectJavaScript(
      `window.__questlySetInteractive && window.__questlySetInteractive(${JSON.stringify(interactive)}); true;`,
    );
  }, [ready, interactive]);

  const overlayPayload = useMemo(() => {
    const validMarkers = markers.filter((m) =>
      isValidCoordinate(m.point.latitude, m.point.longitude),
    );
    const validCircles = circles.filter((c) =>
      isValidCoordinate(c.center.latitude, c.center.longitude),
    );
    const validPolyline = (polyline ?? []).filter((p) =>
      isValidCoordinate(p.latitude, p.longitude),
    );
    const validUser =
      userLocation &&
      isValidCoordinate(userLocation.latitude, userLocation.longitude)
        ? userLocation
        : null;

    return JSON.stringify({
      markers: validMarkers,
      circles: validCircles,
      polyline: validPolyline,
      userLocation: validUser,
    });
  }, [markers, circles, polyline, userLocation]);

  useEffect(() => {
    if (!ready) {
      return;
    }
    webViewRef.current?.injectJavaScript(
      `window.__questlySetOverlays && window.__questlySetOverlays(${overlayPayload}); true;`,
    );
  }, [ready, overlayPayload]);

  const handleMessage = (event: WebViewMessageEvent) => {
    let parsed: BridgeMessage;
    try {
      parsed = JSON.parse(event.nativeEvent.data) as BridgeMessage;
    } catch {
      return;
    }

    switch (parsed.type) {
      case "ready":
        setReady(true);
        break;
      case "pan":
        gate.current = cameraAfterPan(gate.current);
        break;
      case "press":
        latest.current.onPress?.(parsed.point);
        break;
      case "markerPress":
        latest.current.onMarkerPress?.(parsed.id);
        break;
      case "markerDragEnd":
        latest.current.onMarkerDragEnd?.(parsed.id, parsed.point);
        break;
      case "region":
        latest.current.onRegionChange?.(parsed.region);
        break;
    }
  };

  return (
    <View
      style={[styles.map, style]}
      pointerEvents={interactive ? "auto" : "none"}
    >
      <WebView<unknown>
        ref={webViewRef}
        style={styles.webview}
        originWhitelist={["*"]}
        source={{ html: initialHtml, baseUrl: "https://questly.app" }}
        javaScriptEnabled
        domStorageEnabled
        scrollEnabled={false}
        overScrollMode="never"
        setBuiltInZoomControls={false}
        mixedContentMode="compatibility"
        onMessage={handleMessage}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  map: { flex: 1, backgroundColor: "#e8eef5", overflow: "hidden" },
  webview: { flex: 1, backgroundColor: "#e8eef5" },
});
