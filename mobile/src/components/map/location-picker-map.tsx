import { Fonts, colors } from "@/constants/theme";
import {
  reverseGeocode,
  searchLocations,
  type LocationSuggestion,
} from "@/lib/geocoding";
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
  Keyboard,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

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

const SEARCH_DEBOUNCE_MS = 450;
const PRECISE_ZOOM_DELTA = 0.005;

function roundPoint(point: LatLng): LatLng {
  return {
    latitude: Number(point.latitude.toFixed(6)),
    longitude: Number(point.longitude.toFixed(6)),
  };
}

/**
 * Pick a quest's coordinates on a full-screen map with location search
 * autocomplete, paired with a non-interactive inline preview card on the
 * publish form.
 */
export function LocationPickerMap({
  value,
  onChange,
  userLocation,
  locating = false,
  onLocate,
  locationNotice = null,
  onDismissNotice,
  height = 200,
}: LocationPickerMapProps) {
  const insets = useSafeAreaInsets();

  // Inline preview camera + label.
  const [previewCamera, setPreviewCamera] = useState<MapRegion>(() =>
    computeMapRegion(value ? [value] : [], userLocation),
  );
  const [previewToken, setPreviewToken] = useState(0);
  const [confirmedLabel, setConfirmedLabel] = useState<string | null>(null);

  // Full-screen modal state.
  const [expanded, setExpanded] = useState(false);
  const [draft, setDraft] = useState<LatLng | null>(value);
  const [draftLabel, setDraftLabel] = useState<string | null>(null);
  const [modalCamera, setModalCamera] = useState<MapRegion>(() =>
    computeMapRegion(value ? [value] : [], userLocation),
  );
  const [modalToken, setModalToken] = useState(0);

  // Location search dropdown state (active inside the full-screen modal).
  const [query, setQuery] = useState("");
  const [searching, setSearching] = useState(false);
  const [suggestions, setSuggestions] = useState<LocationSuggestion[]>([]);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [searchEmpty, setSearchEmpty] = useState(false);
  // Prevents a suggestion pick from re-triggering a search for its own title.
  const skipNextSearch = useRef(false);

  // The user has taken the pin. Set on a tap, drag, or search pick, and never
  // cleared: an automatic placement must not overwrite a location they chose.
  const touched = useRef(false);
  const autoPlacedFor = useRef<string | null>(null);

  const previewMarkers = useMemo<MapMarker[]>(
    () => (value ? [{ id: "picked", point: value, label: "Lokasi Quest" }] : []),
    [value],
  );

  const modalMarkers = useMemo<MapMarker[]>(
    () =>
      draft
        ? [{ id: "picked", point: draft, label: "Lokasi Quest", draggable: true }]
        : [],
    [draft],
  );

  // Resolve a human-readable street/area label whenever a point is set without
  // an explicit label (e.g. auto-pinned at GPS or tapped on the map).
  useEffect(() => {
    if (!value || confirmedLabel) {
      return;
    }
    const controller = new AbortController();
    void reverseGeocode(value, controller.signal).then((resolved) => {
      if (!controller.signal.aborted && resolved) {
        setConfirmedLabel(resolved);
      }
    });
    return () => controller.abort();
  }, [confirmedLabel, value]);

  useEffect(() => {
    if (!expanded || !draft || draftLabel) {
      return;
    }
    const controller = new AbortController();
    void reverseGeocode(draft, controller.signal).then((resolved) => {
      if (!controller.signal.aborted && resolved) {
        setDraftLabel(resolved);
      }
    });
    return () => controller.abort();
  }, [draft, draftLabel, expanded]);

  const commit = (point: LatLng, label: string | null = null) => {
    if (!isValidCoordinate(point.latitude, point.longitude)) {
      return;
    }
    const rounded = roundPoint(point);
    onChange(rounded);
    setConfirmedLabel(label);
    setPreviewCamera(computeMapRegion([rounded], rounded));
    setPreviewToken((token) => token + 1);
  };

  // The first real fix, adopted as the pin — once per fix, and only while the
  // user has not chosen a point themselves.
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
    commit(placement.point, null);
    // `commit` is stable in behaviour and the guard refs make this idempotent.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [userLocation, value]);

  // Debounced Nominatim search while the full-screen modal is open.
  useEffect(() => {
    if (!expanded) {
      return;
    }
    if (skipNextSearch.current) {
      skipNextSearch.current = false;
      return;
    }
    const trimmed = query.trim();
    if (trimmed.length < 3) {
      return;
    }

    const controller = new AbortController();
    const timer = setTimeout(() => {
      setSearching(true);
      setSearchError(null);
      setSearchEmpty(false);
      void searchLocations(trimmed, controller.signal)
        .then((results) => {
          if (controller.signal.aborted) {
            return;
          }
          setSuggestions(results);
          setSearchEmpty(results.length === 0);
          setSearching(false);
        })
        .catch(() => {
          if (controller.signal.aborted) {
            return;
          }
          setSuggestions([]);
          setSearchError("Could not search right now — tap the map instead.");
          setSearching(false);
        });
    }, SEARCH_DEBOUNCE_MS);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [expanded, query]);

  const handleQueryChange = (text: string) => {
    setQuery(text);
    if (text.trim().length < 3) {
      setSuggestions([]);
      setSearching(false);
      setSearchError(null);
      setSearchEmpty(false);
    }
  };

  const openFullMap = () => {
    const startPoint = value ?? userLocation;
    setDraft(value);
    setDraftLabel(confirmedLabel);
    setQuery("");
    setSuggestions([]);
    setSearchError(null);
    setSearchEmpty(false);
    setSearching(false);
    setModalCamera(computeMapRegion(startPoint ? [startPoint] : [], userLocation));
    setModalToken((token) => token + 1);
    setExpanded(true);
  };

  const closeFullMap = () => {
    Keyboard.dismiss();
    setExpanded(false);
  };

  const confirmFullMap = () => {
    Keyboard.dismiss();
    if (draft && isValidCoordinate(draft.latitude, draft.longitude)) {
      touched.current = true;
      commit(draft, draftLabel);
    }
    setExpanded(false);
  };

  const selectSuggestion = (item: LocationSuggestion) => {
    Keyboard.dismiss();
    touched.current = true;
    skipNextSearch.current = true;
    setQuery(item.title);
    setSuggestions([]);
    setSearchEmpty(false);
    setSearchError(null);
    setDraft(item.point);
    setDraftLabel(item.title);
    setModalCamera({
      latitude: item.point.latitude,
      longitude: item.point.longitude,
      latitudeDelta: PRECISE_ZOOM_DELTA,
      longitudeDelta: PRECISE_ZOOM_DELTA,
    });
    setModalToken((token) => token + 1);
  };

  const clearSearch = () => {
    setQuery("");
    setSuggestions([]);
    setSearchError(null);
    setSearchEmpty(false);
    setSearching(false);
  };

  const locateInPreview = () => {
    void onLocate().then((point) => {
      if (point) {
        touched.current = true;
        commit(point, null);
      }
    });
  };

  const locateInModal = () => {
    Keyboard.dismiss();
    void onLocate().then((point) => {
      if (point && isValidCoordinate(point.latitude, point.longitude)) {
        const rounded = roundPoint(point);
        touched.current = true;
        setDraft(rounded);
        setDraftLabel(null);
        setSuggestions([]);
        setSearchEmpty(false);
        setModalCamera({
          latitude: rounded.latitude,
          longitude: rounded.longitude,
          latitudeDelta: PRECISE_ZOOM_DELTA,
          longitudeDelta: PRECISE_ZOOM_DELTA,
        });
        setModalToken((token) => token + 1);
      }
    });
  };

  const showDropdown =
    suggestions.length > 0 || Boolean(searchError) || searchEmpty;

  const previewReadout = value
    ? confirmedLabel || "Lokasi dipilih di peta (ketuk untuk ubah)"
    : "Ketuk untuk cari atau pilih lokasi di peta";

  const topOffset = Math.max(insets.top, 12) + 8;

  return (
    <>
      <View style={[styles.container, { height }]}>
        <QuestMap
          region={previewCamera}
          cameraToken={previewToken}
          markers={previewMarkers}
          userLocation={userLocation}
          interactive={false}
        />

        {/* Tapping anywhere on the preview opens the full-screen picker. */}
        <Pressable
          style={StyleSheet.absoluteFill}
          onPress={openFullMap}
          accessibilityRole="button"
          accessibilityLabel="Open full map to choose quest location"
        />

        <View style={styles.topRow} pointerEvents="box-none">
          <Pressable
            style={styles.pillButton}
            onPress={openFullMap}
            accessibilityRole="button"
            accessibilityLabel="Buka peta penuh"
          >
            <Ionicons name="expand" size={14} color={colors.primary} />
            <Text style={styles.pillText}>Peta penuh</Text>
          </Pressable>

          <Pressable
            style={styles.pillButton}
            onPress={locateInPreview}
            disabled={locating}
            accessibilityRole="button"
            accessibilityLabel="Gunakan lokasi saat ini"
          >
            {locating ? (
              <ActivityIndicator size="small" color={colors.primary} />
            ) : (
              <Ionicons name="locate" size={15} color={colors.primary} />
            )}
            <Text style={styles.pillText}>Lokasi saat ini</Text>
          </Pressable>
        </View>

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

        <Pressable style={styles.readout} onPress={openFullMap}>
          <Ionicons name="pin" size={13} color={colors.primary} />
          <Text style={styles.readoutText} numberOfLines={1}>
            {previewReadout}
          </Text>
          <Ionicons
            name="chevron-forward"
            size={14}
            color={colors.textTertiary}
          />
        </Pressable>
      </View>

      <Modal
        visible={expanded}
        animationType="slide"
        presentationStyle="fullScreen"
        onRequestClose={closeFullMap}
      >
        <View style={styles.modalRoot}>
          <QuestMap
            region={modalCamera}
            cameraToken={modalToken}
            markers={modalMarkers}
            userLocation={userLocation}
            interactive
            onPress={(point) => {
              if (!isValidCoordinate(point.latitude, point.longitude)) {
                return;
              }
              Keyboard.dismiss();
              setSuggestions([]);
              setSearchEmpty(false);
              touched.current = true;
              setDraft(roundPoint(point));
              setDraftLabel(null);
            }}
            onMarkerDragEnd={(_id, point) => {
              if (!isValidCoordinate(point.latitude, point.longitude)) {
                return;
              }
              Keyboard.dismiss();
              setSuggestions([]);
              setSearchEmpty(false);
              touched.current = true;
              setDraft(roundPoint(point));
              setDraftLabel(null);
            }}
            onRegionChange={setModalCamera}
          />

          {/* Top search bar + close & locate buttons */}
          <View
            style={[styles.modalTopOverlay, { top: topOffset }]}
            pointerEvents="box-none"
          >
            <View style={styles.modalHeader}>
              <Pressable
                style={styles.iconButton}
                onPress={closeFullMap}
                accessibilityRole="button"
                accessibilityLabel="Close full map"
              >
                <Ionicons name="close" size={20} color={colors.textPrimary} />
              </Pressable>

              <View style={styles.searchBox}>
                <Ionicons
                  name="search"
                  size={16}
                  color={colors.textTertiary}
                />
                <TextInput
                  style={styles.searchInput}
                  value={query}
                  onChangeText={handleQueryChange}
                  placeholder="Search address, street, landmark..."
                  placeholderTextColor={colors.textTertiary}
                  returnKeyType="search"
                  autoCorrect={false}
                  autoCapitalize="none"
                />
                {searching ? (
                  <ActivityIndicator size="small" color={colors.primary} />
                ) : query.length > 0 ? (
                  <Pressable
                    onPress={clearSearch}
                    hitSlop={8}
                    accessibilityRole="button"
                    accessibilityLabel="Clear search"
                  >
                    <Ionicons
                      name="close-circle"
                      size={17}
                      color={colors.textTertiary}
                    />
                  </Pressable>
                ) : null}
              </View>

              <Pressable
                style={styles.iconButton}
                onPress={locateInModal}
                disabled={locating}
                accessibilityRole="button"
                accessibilityLabel="Center on my current location"
              >
                {locating ? (
                  <ActivityIndicator size="small" color={colors.primary} />
                ) : (
                  <Ionicons name="locate" size={20} color={colors.primary} />
                )}
              </Pressable>
            </View>

            {showDropdown ? (
              <View style={styles.dropdownCard}>
                {searchError ? (
                  <View style={styles.dropdownStatusRow}>
                    <Ionicons
                      name="alert-circle-outline"
                      size={16}
                      color={colors.textTertiary}
                    />
                    <Text style={styles.dropdownStatusText}>{searchError}</Text>
                  </View>
                ) : searchEmpty ? (
                  <View style={styles.dropdownStatusRow}>
                    <Ionicons
                      name="search-outline"
                      size={16}
                      color={colors.textTertiary}
                    />
                    <Text style={styles.dropdownStatusText}>
                      No matching places found — try another name or tap the map.
                    </Text>
                  </View>
                ) : (
                  <ScrollView
                    style={styles.dropdownList}
                    keyboardShouldPersistTaps="handled"
                  >
                    {suggestions.map((item, idx) => (
                      <Pressable
                        key={item.id}
                        style={[
                          styles.dropdownItem,
                          idx > 0 && styles.dropdownItemBorder,
                        ]}
                        onPress={() => selectSuggestion(item)}
                        accessibilityRole="button"
                        accessibilityLabel={`Select ${item.title}`}
                      >
                        <View style={styles.dropdownIconBadge}>
                          <Ionicons
                            name="location-outline"
                            size={16}
                            color={colors.primary}
                          />
                        </View>
                        <View style={styles.dropdownCopy}>
                          <Text style={styles.dropdownTitle} numberOfLines={1}>
                            {item.title}
                          </Text>
                          {item.subtitle ? (
                            <Text
                              style={styles.dropdownSubtitle}
                              numberOfLines={1}
                            >
                              {item.subtitle}
                            </Text>
                          ) : null}
                        </View>
                      </Pressable>
                    ))}
                  </ScrollView>
                )}
              </View>
            ) : null}

            {locationNotice && !showDropdown ? (
              <View style={styles.modalNotice}>
                <Ionicons name="information-circle" size={14} color="#ffffff" />
                <Text style={styles.noticeText}>{locationNotice}</Text>
                {onDismissNotice ? (
                  <Pressable onPress={onDismissNotice} hitSlop={6}>
                    <Ionicons name="close" size={14} color="#ffffff" />
                  </Pressable>
                ) : null}
              </View>
            ) : null}
          </View>

          {/* Bottom confirmation sheet */}
          <View
            style={[
              styles.modalFooter,
              { paddingBottom: Math.max(insets.bottom, 16) + 8 },
            ]}
          >
            <View style={styles.modalCoordRow}>
              <Ionicons name="location" size={18} color={colors.primary} />
              <View style={styles.modalCoordCopy}>
                <Text style={styles.modalCoordLabel} numberOfLines={1}>
                  {draftLabel ??
                    (draft ? "Selected coordinates" : "Tap anywhere on the map")}
                </Text>
                <Text style={styles.modalCoordValue}>
                  {draft
                    ? `${draft.latitude.toFixed(6)}, ${draft.longitude.toFixed(6)}`
                    : "Search above, drop a pin, or drag to adjust"}
                </Text>
              </View>
            </View>

            <Pressable
              style={[
                styles.confirmButton,
                !draft && styles.confirmButtonDisabled,
              ]}
              onPress={confirmFullMap}
              disabled={!draft}
              accessibilityRole="button"
              accessibilityLabel="Confirm quest location"
            >
              <Text style={styles.confirmButtonText}>Confirm location</Text>
            </Pressable>
          </View>
        </View>
      </Modal>
    </>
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
  topRow: {
    position: "absolute",
    top: 10,
    left: 10,
    right: 10,
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    gap: 8,
  },
  pillButton: {
    flexDirection: "row",
    alignItems: "center",
    gap: 5,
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
  pillText: {
    fontSize: 11,
    fontWeight: "600",
    color: colors.primary,
    fontFamily: Fonts?.sans,
  },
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
    fontSize: 11,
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
    backgroundColor: "rgba(255,255,255,0.95)",
    borderRadius: 10,
    paddingHorizontal: 10,
    paddingVertical: 8,
  },
  readoutText: {
    flex: 1,
    fontSize: 11,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  modalRoot: {
    flex: 1,
    backgroundColor: "#e8eef5",
  },
  modalTopOverlay: {
    position: "absolute",
    left: 14,
    right: 14,
    gap: 8,
  },
  modalHeader: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
  },
  iconButton: {
    width: 42,
    height: 42,
    borderRadius: 21,
    backgroundColor: "#ffffff",
    alignItems: "center",
    justifyContent: "center",
    shadowColor: "#000000",
    shadowOpacity: 0.14,
    shadowRadius: 8,
    shadowOffset: { width: 0, height: 2 },
    elevation: 4,
  },
  searchBox: {
    flex: 1,
    height: 42,
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    backgroundColor: "#ffffff",
    borderRadius: 999,
    paddingHorizontal: 14,
    shadowColor: "#000000",
    shadowOpacity: 0.14,
    shadowRadius: 8,
    shadowOffset: { width: 0, height: 2 },
    elevation: 4,
  },
  searchInput: {
    flex: 1,
    fontSize: 13,
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
    paddingVertical: 0,
  },
  dropdownCard: {
    backgroundColor: "#ffffff",
    borderRadius: 16,
    overflow: "hidden",
    shadowColor: "#000000",
    shadowOpacity: 0.16,
    shadowRadius: 12,
    shadowOffset: { width: 0, height: 4 },
    elevation: 6,
  },
  dropdownList: {
    maxHeight: 240,
  },
  dropdownItem: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    paddingHorizontal: 14,
    paddingVertical: 11,
  },
  dropdownItemBorder: {
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: colors.border,
  },
  dropdownIconBadge: {
    width: 30,
    height: 30,
    borderRadius: 15,
    backgroundColor: colors.primaryLight,
    alignItems: "center",
    justifyContent: "center",
  },
  dropdownCopy: {
    flex: 1,
    gap: 2,
  },
  dropdownTitle: {
    fontSize: 13,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  dropdownSubtitle: {
    fontSize: 11,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  dropdownStatusRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    paddingHorizontal: 14,
    paddingVertical: 12,
  },
  dropdownStatusText: {
    flex: 1,
    fontSize: 12,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  modalNotice: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    backgroundColor: "rgba(30,30,30,0.85)",
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 7,
  },
  modalFooter: {
    position: "absolute",
    left: 0,
    right: 0,
    bottom: 0,
    backgroundColor: "#ffffff",
    borderTopLeftRadius: 20,
    borderTopRightRadius: 20,
    paddingHorizontal: 20,
    paddingTop: 16,
    gap: 14,
    shadowColor: "#000000",
    shadowOpacity: 0.14,
    shadowRadius: 12,
    shadowOffset: { width: 0, height: -4 },
    elevation: 10,
  },
  modalCoordRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
  },
  modalCoordCopy: {
    flex: 1,
    gap: 2,
  },
  modalCoordLabel: {
    fontSize: 12,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  modalCoordValue: {
    fontSize: 12,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  confirmButton: {
    height: 48,
    borderRadius: 999,
    backgroundColor: colors.primary,
    alignItems: "center",
    justifyContent: "center",
  },
  confirmButtonDisabled: {
    opacity: 0.45,
  },
  confirmButtonText: {
    fontSize: 15,
    fontWeight: "700",
    color: "#ffffff",
    fontFamily: Fonts?.sans,
  },
});
