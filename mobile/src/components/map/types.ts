import type { StyleProp, ViewStyle } from "react-native";

import type { LatLng, MapRegion } from "@/lib/map";

/**
 * The props the two platform implementations of `QuestMap` share.
 *
 * `QuestMap` is the only component that knows a map library exists. Everything
 * above it — discovery, the pin picker, the route view — is written once against
 * this interface, so the native and web renderers cannot drift in behaviour:
 * they can only differ in how they draw.
 */
export interface MapMarker {
  id: string;
  point: LatLng;
  /** Short text drawn inside the pin — a payout, for example. */
  label?: string;
  selected?: boolean;
  /**
   * The marker is the *centre of an area*, not a destination. Drawn hollow and
   * paired with a circle, so nobody mistakes it for the exact address.
   */
  approximate?: boolean;
  /** The pin picker's single pin: the user drags it to move the coordinate. */
  draggable?: boolean;
  /** When > 1, renders a distinct circular cluster bubble with this count. */
  clusterCount?: number;
}

export interface MapCircle {
  id: string;
  center: LatLng;
  radiusM: number;
  color?: string;
}

export interface QuestMapProps {
  /** What the map should be showing. Change it to move the camera. */
  region: MapRegion;
  /**
   * Bump this to command a recenter. It moves the camera even when `region` is
   * unchanged — which is the whole point, since "Locate me" after a pan resolves
   * to the same coordinates the map already had.
   */
  cameraToken?: number;
  markers?: MapMarker[];
  circles?: MapCircle[];
  /** Route geometry, drawn as one polyline. */
  polyline?: LatLng[] | null;
  /** The caller's own position, drawn as a distinct dot. */
  userLocation?: LatLng | null;
  /** `false` renders a preview that ignores taps — the mini-map on the sheet. */
  interactive?: boolean;
  /** A tap on empty canvas, in map coordinates. */
  onPress?: (point: LatLng) => void;
  onMarkerPress?: (id: string) => void;
  /** A draggable pin was moved. Only the pin picker uses this. */
  onMarkerDragEnd?: (id: string, point: LatLng) => void;
  /** The camera settled somewhere, because the user panned or zoomed. */
  onRegionChange?: (region: MapRegion) => void;
  style?: StyleProp<ViewStyle>;
}

/** Marker fill, matching the app's primary colour. */
export const MARKER_COLOR = "#056dff";
/** The approximate-area fill: translucent primary. */
export const AREA_COLOR = "#056dff";
