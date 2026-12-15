import type { ReactNode } from "react";
import {
  Keyboard,
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  View,
  type ScrollViewProps,
  type StyleProp,
  type ViewStyle,
} from "react-native";
import { SafeAreaView, type Edge } from "react-native-safe-area-context";

import { Pressable } from "@/components/ui/pressable";
import { LAYOUT } from "@/constants/theme";

/**
 * The root of every screen.
 *
 * One place owns the `SafeAreaView` background, the optional keyboard-avoiding
 * wrapper, the scroll container and the app's standard content gutter/rhythm:
 * `grow gap-5 px-5 pt-2 pb-8`. A screen with a `FlatList` passes `scroll={false}`
 * and puts `LAYOUT.listContent` / `LAYOUT.listContentEmpty` on the list, so the
 * list keeps full-bleed scrollbars while its rows share the same gutter.
 *
 * `header` sits above the scroll body (and above the keyboard wrapper) so a
 * sub-screen's `AppHeader` never scrolls away. `footer` stays at the bottom of
 * the screen, inside the keyboard wrapper, for a fixed submit bar.
 */
export interface ScreenProps {
  children: ReactNode;
  /** Safe-area edges. Tabs use `["top"]`; pushed screens `["top", "bottom"]`. */
  edges?: Edge[];
  /** `false` renders a plain `View` for a screen that owns its own `FlatList`. */
  scroll?: boolean;
  /** Wrap the body in a `KeyboardAvoidingView` (forms). */
  keyboardAvoiding?: boolean;
  /** Wrap the body in a full-size `Pressable` that dismisses the keyboard. */
  dismissKeyboardOnTap?: boolean;
  /** Fixed bar above the scroll body, usually an `AppHeader`. */
  header?: ReactNode;
  /** Fixed action bar below the scroll body, inside the keyboard wrapper. */
  footer?: ReactNode;
  /** Modals and other overlays rendered as a sibling of the scroll body. */
  overlay?: ReactNode;
  /** Override the default `LAYOUT.scrollContent` on a scrolling screen. */
  contentContainerClassName?: string;
  contentContainerStyle?: StyleProp<ViewStyle>;
  refreshControl?: ScrollViewProps["refreshControl"];
  scrollViewProps?: Omit<
    ScrollViewProps,
    "contentContainerClassName" | "contentContainerStyle" | "refreshControl"
  >;
  /** Extra classes for the scroll body or the non-scrolling container. */
  className?: string;
}

export function Screen({
  children,
  edges = ["top"],
  scroll = true,
  keyboardAvoiding = false,
  dismissKeyboardOnTap = false,
  header,
  footer,
  overlay,
  contentContainerClassName,
  contentContainerStyle,
  refreshControl,
  scrollViewProps,
  className,
}: ScreenProps) {
  const body = scroll ? (
    <ScrollView
      className={`flex-1 bg-background ${className ?? ""}`}
      contentContainerClassName={
        contentContainerClassName ?? LAYOUT.scrollContent
      }
      contentContainerStyle={contentContainerStyle}
      showsVerticalScrollIndicator={false}
      keyboardShouldPersistTaps={
        keyboardAvoiding || dismissKeyboardOnTap ? "handled" : undefined
      }
      refreshControl={refreshControl}
      {...scrollViewProps}
    >
      {children}
    </ScrollView>
  ) : (
    <View className={`flex-1 ${className ?? ""}`}>{children}</View>
  );

  const withFooter = footer ? (
    <View className="flex-1">
      {body}
      {footer}
    </View>
  ) : (
    body
  );

  const withKeyboard = keyboardAvoiding ? (
    <KeyboardAvoidingView
      className="flex-1"
      behavior={Platform.OS === "ios" ? "padding" : "height"}
    >
      {dismissKeyboardOnTap ? (
        <Pressable className="flex-1" onPress={Keyboard.dismiss}>
          {withFooter}
        </Pressable>
      ) : (
        withFooter
      )}
    </KeyboardAvoidingView>
  ) : dismissKeyboardOnTap ? (
    <Pressable className="flex-1" onPress={Keyboard.dismiss}>
      {withFooter}
    </Pressable>
  ) : (
    withFooter
  );

  return (
    <SafeAreaView className={LAYOUT.screen} edges={edges}>
      {header}
      {withKeyboard}
      {overlay}
    </SafeAreaView>
  );
}
