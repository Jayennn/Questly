import { type ComponentPropsWithRef, type ReactNode, type Ref } from "react";
import {
  type StyleProp,
  type TextStyle,
  type TextInput,
  type ViewStyle,
} from "react-native";

import {
  Input as GsInput,
  InputField,
  InputSlot,
} from "@/components/ui/input/index";
import { FormControl } from "@/components/ui/form-control/index";
import { Text } from "@/components/ui/text/index";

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

  return (
    <FormControl className="w-full gap-1.5" isInvalid={hasError}>
      {label ? (
        <Text className="text-sm font-semibold text-foreground" style={labelStyle}>
          {label}
        </Text>
      ) : null}

      <GsInput
        className="h-13 w-full flex-row items-center gap-2.5 rounded-full border border-input bg-background px-4 data-[focus=true]:border-primary data-[invalid=true]:border-destructive"
        style={inputContainerStyle}
      >
        {leftAccessory ? <InputSlot>{leftAccessory}</InputSlot> : null}

        <InputField
          ref={ref as ComponentPropsWithRef<typeof InputField>["ref"]}
          className="h-full flex-1 text-[15px] text-foreground placeholder:text-muted-foreground"
          {...textInputProps}
        />

        {rightAccessory ? <InputSlot>{rightAccessory}</InputSlot> : null}
      </GsInput>

      {hasError ? (
        <Text
          className="mt-0.5 text-xs text-destructive"
          style={errorStyle}
          accessibilityRole="alert"
        >
          {error}
        </Text>
      ) : helperText ? (
        <Text className="mt-0.5 text-xs text-muted-foreground">{helperText}</Text>
      ) : null}
    </FormControl>
  );
}
