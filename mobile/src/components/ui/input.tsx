import { type ComponentPropsWithRef, type ReactNode, type Ref } from "react";
import {
  type StyleProp,
  type TextStyle,
  type TextInput,
  type ViewStyle,
} from "react-native";
import Animated from "react-native-reanimated";

import {
  enterFade,
  exitFade,
  layoutTransition,
} from "@/components/motion/animations";
import {
  Input as GsInput,
  InputField,
  InputSlot,
} from "@/components/ui/input/index";
import { FormControl } from "@/components/ui/form-control/index";
import { Text } from "@/components/ui/text/index";
import { colors } from "@/constants/theme";
import { useMotionConfig } from "@/lib/motion";

export interface InputProps extends Omit<ComponentPropsWithRef<typeof TextInput>, "ref"> {
  /** Ref forwarded to the underlying `TextInput` */
  ref?: Ref<TextInput>;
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
  /** Style override for the input box wrapper. Prefer `className`. */
  inputContainerStyle?: StyleProp<ViewStyle>;
  /** Style override for the label text. Prefer `className`. */
  labelStyle?: StyleProp<TextStyle>;
  /** Style override for the error text. Prefer `className`. */
  errorStyle?: StyleProp<TextStyle>;
}

/**
 * The app's text field, on gluestack's Input.
 *
 * Label, error and helper are slots here because every form in the app asks for
 * them in that order; a screen that used the compound API directly would repeat
 * the same three-part structure at each field. The invalid state is derived from
 * `error`, so a caller cannot show a red border without a message.
 *
 * `FormControl` is used rather than bare `Input` because it is what carries the
 * `isInvalid` flag down to the field and the label for accessibility.
 */
export function Input({
  ref,
  label,
  error,
  helperText,
  leftAccessory,
  rightAccessory,
  inputContainerStyle,
  labelStyle,
  errorStyle,
  ...textInputProps
}: InputProps) {
  const hasError = Boolean(error);
  const isReadOnly = textInputProps.editable === false;
  const { reduced } = useMotionConfig();

  return (
    <FormControl className="w-full gap-2" isInvalid={hasError}>
      {label ? (
        <Text
          className="text-sm font-semibold tracking-tight text-foreground"
          style={labelStyle}
        >
          {label}
        </Text>
      ) : null}

      <GsInput
        className={`h-14 w-full flex-row items-center gap-3 rounded-2xl border-[1.5px] border-input px-4 data-[focus=true]:border-primary data-[invalid=true]:border-destructive ${
          isReadOnly ? "bg-secondary" : "bg-background"
        }`}
        style={inputContainerStyle}
      >
        {leftAccessory ? <InputSlot>{leftAccessory}</InputSlot> : null}

        {/*
          `placeholderTextColor` is set here rather than left to a
          `placeholder:text-*` utility: that variant does not reach a React
          Native `TextInput`, so on a device the hint rendered in the platform's
          default grey while web showed the token. A caller that passes its own
          still wins, because the spread follows this line.
        */}
        {/*
          The field carries the label as its accessible name. Without it the
          accessibility tree announces the adapter's fallback ("Input Field"),
          so a screen reader user cannot tell the email field from the password
          one. A caller's own `accessibilityLabel` still wins below.
        */}
        <InputField
          ref={ref as ComponentPropsWithRef<typeof InputField>["ref"]}
          className={`h-full flex-1 text-base ${
            isReadOnly ? "text-muted-foreground" : "text-foreground"
          }`}
          placeholderTextColor={colors.textTertiary}
          accessibilityLabel={label}
          {...textInputProps}
        />

        {rightAccessory ? <InputSlot>{rightAccessory}</InputSlot> : null}
      </GsInput>

      {hasError ? (
        <Animated.View
          layout={layoutTransition(reduced)}
          entering={enterFade(reduced)}
          exiting={exitFade(reduced)}
        >
          <Text
            className="mt-0.5 text-[13px] leading-5 text-destructive"
            style={errorStyle}
            accessibilityRole="alert"
          >
            {error}
          </Text>
        </Animated.View>
      ) : helperText ? (
        <Animated.View
          layout={layoutTransition(reduced)}
          entering={enterFade(reduced)}
          exiting={exitFade(reduced)}
        >
          <Text className="mt-0.5 text-[13px] leading-5 text-muted-foreground">
            {helperText}
          </Text>
        </Animated.View>
      ) : null}
    </FormControl>
  );
}
