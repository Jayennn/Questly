import { colors, radius } from "@/constants/theme";
import { useState, type ComponentPropsWithRef, type ReactNode } from "react";
import {
  StyleSheet,
  Text,
  TextInput,
  type StyleProp,
  type TextInputProps,
  type TextStyle,
  type ViewStyle,
  View,
} from "react-native";

export interface InputProps extends TextInputProps {
  /** Optional ref forwarded to TextInput */
  ref?: ComponentPropsWithRef<typeof TextInput>["ref"];
  /** Optional label displayed above the input */
  label?: string;
  /** Optional error message displayed below the input */
  error?: string;
  /** Optional helper text displayed below the input when there is no error */
  helperText?: string;
  /** Left icon or accessory element */
  leftAccessory?: ReactNode;
  /** Right icon or accessory element (e.g. eye toggle, clear button) */
  rightAccessory?: ReactNode;
  /** Style override for the outermost container */
  containerStyle?: StyleProp<ViewStyle>;
  /** Style override for the input box wrapper */
  inputContainerStyle?: StyleProp<ViewStyle>;
  /** Style override for the label text */
  labelStyle?: StyleProp<TextStyle>;
  /** Style override for the error text */
  errorStyle?: StyleProp<TextStyle>;
}

export function Input({
  ref,
  label,
  error,
  helperText,
  leftAccessory,
  rightAccessory,
  containerStyle,
  inputContainerStyle,
  labelStyle,
  errorStyle,
  style,
  onFocus,
  onBlur,
  placeholderTextColor = "#9699a2",
  ...textInputProps
}: InputProps) {
  const [isFocused, setIsFocused] = useState(false);

  const handleFocus: TextInputProps["onFocus"] = (e) => {
    setIsFocused(true);
    onFocus?.(e);
  };

  const handleBlur: TextInputProps["onBlur"] = (e) => {
    setIsFocused(false);
    onBlur?.(e);
  };

  const hasError = Boolean(error);

  return (
    <View style={[styles.container, containerStyle]}>
      {label ? <Text style={[styles.label, labelStyle]}>{label}</Text> : null}

      <View
        style={[
          styles.inputWrapper,
          isFocused && styles.inputWrapperFocused,
          hasError && styles.inputWrapperError,
          inputContainerStyle,
        ]}
      >
        {leftAccessory ? (
          <View style={styles.accessoryLeft}>{leftAccessory}</View>
        ) : null}

        <TextInput
          ref={ref}
          style={[styles.input, style]}
          placeholderTextColor={placeholderTextColor}
          onFocus={handleFocus}
          onBlur={handleBlur}
          {...textInputProps}
        />

        {rightAccessory ? (
          <View style={styles.accessoryRight}>{rightAccessory}</View>
        ) : null}
      </View>

      {hasError ? (
        <Text style={[styles.errorText, errorStyle]}>{error}</Text>
      ) : helperText ? (
        <Text style={styles.helperText}>{helperText}</Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    width: "100%",
    gap: 6,
  },
  label: {
    fontSize: 14,
    fontWeight: "600",
    color: colors.textPrimary,
  },
  inputWrapper: {
    width: "100%",
    height: 52,
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#ffffff",
    borderRadius: radius.pill || 12,
    borderWidth: 1,
    borderColor: "#e5e7ec",
    paddingHorizontal: 16,
    gap: 10,
  },
  inputWrapperFocused: {
    borderColor: colors.primary,
  },
  inputWrapperError: {
    borderColor: colors.error,
  },
  input: {
    flex: 1,
    height: "100%",
    fontSize: 15,
    color: colors.textPrimary,
    padding: 0,
  },
  accessoryLeft: {
    justifyContent: "center",
    alignItems: "center",
  },
  accessoryRight: {
    justifyContent: "center",
    alignItems: "center",
  },
  errorText: {
    fontSize: 12,
    color: colors.error,
    marginTop: 2,
  },
  helperText: {
    fontSize: 12,
    color: colors.textSecondary,
    marginTop: 2,
  },
});
