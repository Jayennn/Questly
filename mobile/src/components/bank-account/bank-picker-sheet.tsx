import { Ionicons } from "@expo/vector-icons";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  Modal,
  PanResponder,
  useWindowDimensions,
  View,
} from "react-native";
import Animated, {
  Easing,
  Extrapolation,
  interpolate,
  useAnimatedStyle,
  useSharedValue,
  withSpring,
  withTiming,
} from "react-native-reanimated";

import { BankBadge } from "@/components/bank-account/bank-badge";
import { ABSOLUTE_FILL } from "@/components/motion/animations";
import { Box } from "@/components/ui/box";
import { HStack } from "@/components/ui/hstack";
import { Input } from "@/components/ui/input";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import {
  motionDuration,
  SHEET_EXIT_MS,
  SPRING_SHEET,
  useMotionConfig,
} from "@/lib/motion";
import { useBanks } from "@/lib/queries";
import type { BankDirectoryEntry } from "@/lib/types";

/**
 * Pick one payable bank from the server's catalogue.
 *
 * The list is fetched rather than copied into the client: it is the same closed
 * set the save validates against, so a bank offered here cannot be one the
 * server refuses. Search matches the code and both names, because a user may
 * know the brand, the abbreviation, or the legal entity.
 *
 * The sheet is drawn here rather than by React Native's `animationType="slide"`
 * so it can spring open, follow a drag, and animate out at the exit duration.
 * The native modal only provides the window and the Android back handling; all
 * motion is Reanimated. Under Reduced Motion the sheet stays put and the scrim
 * and panel fade instead, with drag-to-dismiss disabled.
 */
export function BankPickerSheet({
  visible,
  selectedCode,
  onSelect,
  onClose,
}: {
  visible: boolean;
  selectedCode: string;
  onSelect: (code: string) => void;
  onClose: () => void;
}) {
  const banks = useBanks();
  const [query, setQuery] = useState("");
  const { reduced } = useMotionConfig();
  const window = useWindowDimensions();
  const [rendered, setRendered] = useState(visible);
  const [sheetHeight, setSheetHeight] = useState(0);
  const translateY = useSharedValue(window.height);
  const fade = useSharedValue(0);

  const travel = sheetHeight > 0 ? sheetHeight : window.height * 0.75;
  const travelRef = useRef(travel);

  useEffect(() => {
    travelRef.current = travel;
  }, [travel]);

  useEffect(() => {
    if (!visible) {
      return;
    }
    const frame = requestAnimationFrame(() => setRendered(true));
    return () => cancelAnimationFrame(frame);
  }, [visible]);

  useEffect(() => {
    if (!rendered) {
      return;
    }

    if (visible) {
      if (reduced) {
        fade.value = 0;
        fade.value = withTiming(1, {
          duration: motionDuration(true, "enter"),
          easing: Easing.out(Easing.cubic),
        });
      } else {
        translateY.value = travelRef.current;
        translateY.value = withSpring(0, SPRING_SHEET);
      }
      return;
    }

    const duration = reduced ? motionDuration(true, "exit") : SHEET_EXIT_MS;
    if (reduced) {
      fade.value = withTiming(0, {
        duration,
        easing: Easing.in(Easing.quad),
      });
    } else {
      translateY.value = withTiming(travelRef.current, {
        duration,
        easing: Easing.in(Easing.quad),
      });
    }
    const timer = setTimeout(() => setRendered(false), duration + 30);
    return () => clearTimeout(timer);
  }, [fade, reduced, rendered, translateY, visible]);

  const panResponder = useMemo(
    () =>
      PanResponder.create({
        // Do not steal a horizontal swipe, and do not fight the list until the
        // gesture is clearly downward.
        onMoveShouldSetPanResponder: (_event, gesture) =>
          !reduced &&
          gesture.dy > 8 &&
          Math.abs(gesture.dy) > Math.abs(gesture.dx),
        onPanResponderMove: (_event, gesture) => {
          translateY.set(Math.max(0, gesture.dy));
        },
        onPanResponderRelease: (_event, gesture) => {
          if (gesture.dy > 120 || gesture.vy > 0.8) {
            onClose();
          } else {
            translateY.set(withSpring(0, SPRING_SHEET));
          }
        },
        onPanResponderTerminate: () => {
          translateY.set(withSpring(0, SPRING_SHEET));
        },
      }),
    [onClose, reduced, translateY],
  );

  const backdropStyle = useAnimatedStyle(() => ({
    opacity: reduced
      ? fade.value
      : interpolate(
          translateY.value,
          [0, window.height],
          [1, 0],
          Extrapolation.CLAMP,
        ),
  }));

  const sheetStyle = useAnimatedStyle(() => ({
    transform: [{ translateY: reduced ? 0 : translateY.value }],
    opacity: reduced ? fade.value : 1,
  }));

  const needle = query.trim().toLowerCase();
  const rows = (banks.data?.results ?? []).filter(
    (bank) =>
      needle === "" ||
      bank.bank_code.toLowerCase().includes(needle) ||
      bank.short_name.toLowerCase().includes(needle) ||
      bank.full_name.toLowerCase().includes(needle),
  );

  if (!rendered) {
    return null;
  }

  return (
    <Modal
      visible={rendered}
      transparent
      animationType="none"
      onRequestClose={onClose}
    >
      <View className="flex-1 justify-end">
        <Animated.View
          pointerEvents="none"
          style={[ABSOLUTE_FILL, backdropStyle]}
        >
          <Box className="flex-1 bg-foreground/35" />
        </Animated.View>

        <Pressable
          className="absolute inset-0"
          onPress={onClose}
          accessibilityRole="button"
          accessibilityLabel="Close bank list"
        />

        <Animated.View
          style={[
            { width: "100%", maxHeight: "80%", overflow: "hidden" },
            sheetStyle,
          ]}
          onLayout={(event) =>
            setSheetHeight(event.nativeEvent.layout.height)
          }
          {...panResponder.panHandlers}
        >
          <Box className="gap-3 rounded-t-3xl bg-background px-5 pt-3 pb-6">
            {/* The grab handle every other sheet in the app opens with. */}
            <Box className="h-1.5 w-10 self-center rounded-full bg-border" />
            <HStack className="items-center justify-between gap-3">
              <Text size="md" bold className="text-foreground">
                Select Bank
              </Text>
              <Pressable
                onPress={onClose}
                hitSlop={8}
                accessibilityRole="button"
                accessibilityLabel="Close bank list"
              >
                <Ionicons name="close" size={22} color={colors.textPrimary} />
              </Pressable>
            </HStack>

            <Input
              placeholder="Search bank"
              value={query}
              onChangeText={setQuery}
              autoCapitalize="none"
              autoCorrect={false}
              leftAccessory={
                <Ionicons name="search" size={16} color={colors.textTertiary} />
              }
            />

            {banks.isPending ? (
              <ActivityIndicator color={colors.primary} className="py-6" />
            ) : banks.error ? (
              <Box className="items-center py-6">
                <Text
                  size="sm"
                  className="text-center leading-relaxed text-muted-foreground"
                >
                  {describeError(banks.error)}
                </Text>
              </Box>
            ) : (
              <FlatList
                data={rows}
                keyExtractor={(bank) => bank.bank_code}
                keyboardShouldPersistTaps="handled"
                className="grow-0"
                contentContainerClassName="gap-1"
                renderItem={({ item }) => (
                  <BankRow
                    bank={item}
                    selected={item.bank_code === selectedCode}
                    onPress={() => {
                      onSelect(item.bank_code);
                      onClose();
                    }}
                  />
                )}
                ListEmptyComponent={
                  // `View`, not `Box`: VirtualizedList clones the empty
                  // component with a style array, and on web `Box` is a raw
                  // `div`.
                  <View className="items-center py-6">
                    <Text
                      size="sm"
                      className="text-center leading-relaxed text-muted-foreground"
                    >
                      No bank matches that name.
                    </Text>
                  </View>
                }
              />
            )}
          </Box>
        </Animated.View>
      </View>
    </Modal>
  );
}

function BankRow({
  bank,
  selected,
  onPress,
}: {
  bank: BankDirectoryEntry;
  selected: boolean;
  onPress: () => void;
}) {
  return (
    <Pressable
      className={
        selected
          ? "flex-row items-center gap-3 rounded-2xl bg-accent px-3 py-2.5"
          : "flex-row items-center gap-3 rounded-2xl px-3 py-2.5"
      }
      onPress={onPress}
      accessibilityRole="button"
      accessibilityState={{ selected }}
      accessibilityLabel={bank.short_name}
    >
      <BankBadge code={bank.bank_code} />
      <VStack className="min-w-0 flex-1 gap-0.5">
        <Text
          size="sm"
          className="font-medium text-foreground"
          numberOfLines={1}
        >
          {bank.short_name}
        </Text>
        <Text
          size="2xs"
          className="text-tertiary-foreground"
          numberOfLines={1}
        >
          {bank.full_name}
        </Text>
      </VStack>
      {selected ? (
        <Ionicons name="checkmark" size={18} color={colors.primary} />
      ) : null}
    </Pressable>
  );
}
