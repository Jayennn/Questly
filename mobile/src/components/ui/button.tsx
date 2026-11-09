import { LinearGradient } from "expo-linear-gradient";
import type { ReactNode } from "react";
import {
  Pressable,
  StyleSheet,
  Text,
  View,
  type PressableProps,
  type StyleProp,
  type TextStyle,
  type ViewStyle,
} from "react-native";

export type ButtonVariant = "primary" | "secondary" | "outline" | "dark";

export interface ButtonProps extends PressableProps {
  /** Text label displayed inside the button */
  text?: string;
  /** Visual button style variant */
  variant?: ButtonVariant;
  /** Optional icon displayed before the label (or as the main icon) */
  icon?: ReactNode;
  /** Optional icon displayed after the label */
  rightIcon?: ReactNode;
  /** Position of the `icon` prop relative to the text: "left" (default) | "right" */
  iconPosition?: "left" | "right";
  /** Style override for the text */
  textStyle?: StyleProp<TextStyle>;
  /** Style override for the button container */
  style?: StyleProp<ViewStyle>;
}

export function Button({
  text,
  variant = "primary",
  icon,
  rightIcon,
  iconPosition = "left",
  textStyle,
  style,
  disabled,
  ...props
}: ButtonProps) {
  const leftIconNode = iconPosition === "left" ? icon : undefined;
  const rightIconNode =
    rightIcon ?? (iconPosition === "right" ? icon : undefined);

  const isPrimary = variant === "primary";

  const content = (
    <>
      {isPrimary && <View style={styles.innerShadow} pointerEvents="none" />}
      {leftIconNode ? (
        <View style={styles.iconContainer}>{leftIconNode}</View>
      ) : null}
      {text ? (
        <Text
          style={[
            styles.text,
            variant === "secondary" || variant === "outline"
              ? styles.textDark
              : styles.textLight,
            textStyle,
          ]}
        >
          {text}
        </Text>
      ) : null}
      {rightIconNode ? (
        <View style={styles.iconContainer}>{rightIconNode}</View>
      ) : null}
    </>
  );

  return (
    <Pressable
      disabled={disabled}
      style={({ pressed }) => [
        styles.pressable,
        pressed && !disabled && styles.pressed,
        disabled && styles.disabled,
        style,
      ]}
      {...props}
    >
      {isPrimary ? (
        <LinearGradient
          colors={["#056DFF", "#3884FF"]}
          start={{ x: 0, y: 1 }}
          end={{ x: 0, y: 0 }}
          style={styles.baseButton}
        >
          {content}
        </LinearGradient>
      ) : (
        <View style={[styles.baseButton, styles[variant]]}>{content}</View>
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  pressable: {
    width: "100%",
    borderRadius: 999,
  },
  pressed: {
    opacity: 0.88,
    transform: [{ scale: 0.98 }],
  },
  disabled: {
    opacity: 0.5,
  },
  baseButton: {
    width: "100%",
    height: 50,
    flexDirection: "row",
    paddingVertical: 14,
    paddingHorizontal: 24,
    borderRadius: 999,
    alignItems: "center",
    justifyContent: "center",
    overflow: "hidden",
    gap: 10,
    borderWidth: 1.5,
    borderColor: "#045EDE",
  },
  dark: {
    backgroundColor: "#1e1e1e",
    borderColor: "#1e1e1e",
  },
  secondary: {
    backgroundColor: "#f2f2f7",
    borderColor: "#e5e7ec",
  },
  outline: {
    backgroundColor: "transparent",
    borderColor: "#e5e7ec",
  },
  innerShadow: {
    position: "absolute",
    top: 0,
    left: 0,
    right: 0,
    height: 2,
    borderRadius: 999,
    backgroundColor: "#619EFF",
    opacity: 1,
  },
  iconContainer: {
    alignItems: "center",
    justifyContent: "center",
  },
  text: {
    fontSize: 14,
    fontWeight: "600",
  },
  textLight: {
    color: "#ffffff",
  },
  textDark: {
    color: "#1e1e1e",
  },
});
