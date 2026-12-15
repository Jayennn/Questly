import { Ionicons } from "@expo/vector-icons";
import type { ReactNode } from "react";
import {
  ActivityIndicator,
  View,
  type PressableProps,
  type StyleProp,
  type TextStyle,
  type ViewStyle,
} from "react-native";

import {
  Button as GsButton,
  ButtonSpinner,
  ButtonText,
} from "@/components/ui/button/index";
import { colors } from "@/constants/theme";
import { tva, type VariantProps } from "@gluestack-ui/utils/nativewind-utils";

/**
 * The app's button, on gluestack's Button.
 *
 * The public API is the one every screen already calls — `text`, `variant` —
 * and it is deliberately *not* gluestack's compound API. Twenty-odd screens pass
 * a label, and rewriting each to `<Button><ButtonText>…</ButtonText></Button>`
 * would be churn without a behaviour change. What this adapter buys is the parts
 * a screen would otherwise re-invent: press, focus and disabled states from data
 * attributes, a spinner slot, and one place where the palette lives.
 *
 * `variant` names the intent, so no screen names a colour.
 *
 * No animation: buttons change state (idle → loading → success) instantly. Press
 * scale and fade transitions were removed on purpose — controls should respond
 * without motion.
 */
const buttonStyle = tva({
  base: "flex-row items-center justify-center gap-2.5 rounded-full border px-6 py-3.5",
  variants: {
    variant: {
      primary:
        "bg-primary border-primary-dark data-[hover=true]:bg-primary/90 data-[active=true]:bg-primary-dark",
      secondary:
        "bg-secondary border-border data-[hover=true]:bg-secondary/80 data-[active=true]:bg-secondary/70",
      outline:
        "bg-transparent border-input data-[hover=true]:bg-accent data-[active=true]:bg-accent/80",
      dark: "bg-foreground border-foreground data-[hover=true]:bg-foreground/90 data-[active=true]:bg-foreground/80",
    },
  },
  defaultVariants: { variant: "primary" },
});

const buttonTextStyle = tva({
  base: "text-sm font-semibold tracking-tight",
  parentVariants: {
    variant: {
      primary: "text-primary-foreground",
      secondary: "text-secondary-foreground",
      outline: "text-foreground",
      dark: "text-background",
    },
  },
});

export type ButtonVariant = NonNullable<
  VariantProps<typeof buttonStyle>["variant"]
>;

export type ButtonStatus = "idle" | "loading" | "success";

/**
 * The container classes for a busy/success state.
 *
 * The tva variants are not reused here because `bg-primary` and `bg-success/15`
 * would both be present, leaving the winner to stylesheet order. These are
 * explicit, mutually exclusive states.
 */
const BUTTON_BASE =
  "flex-row items-center justify-center gap-2.5 rounded-full border px-6 py-3.5";
const BUSY_VARIANT: Record<ButtonVariant, string> = {
  primary: "bg-primary border-primary-dark",
  secondary: "bg-secondary border-border",
  outline: "bg-transparent border-input",
  dark: "bg-foreground border-foreground",
};
const SPINNER_COLOR: Record<ButtonVariant, string> = {
  primary: colors.background,
  secondary: colors.primary,
  outline: colors.primary,
  dark: colors.background,
};
const CONTENT_STYLE = {
  flexDirection: "row" as const,
  alignItems: "center" as const,
  justifyContent: "center" as const,
  gap: 10,
};

export interface ButtonProps extends Omit<PressableProps, "children"> {
  /**
   * The label, as a plain string. Rendered inside the gluestack text slot so it
   * inherits the variant's colour.
   */
  text?: string;
  /**
   * The label, pre-built. Takes precedence over `text`; a caller that needs a
   * colour the variant does not produce passes its own `Text` here.
   */
  children?: ReactNode;
  /** Visual button style variant */
  variant?: ButtonVariant;
  /** Optional element rendered before the label. An element, not a component. */
  icon?: ReactNode;
  /** Optional element rendered after the label. */
  rightIcon?: ReactNode;
  /** Position of the `icon` prop relative to the text: "left" (default) | "right" */
  iconPosition?: "left" | "right";
  /**
   * Style override for the label. Prefer a variant: the only caller that needs
   * this paints a destructive action, which the variant set does not cover yet.
   */
  textStyle?: StyleProp<TextStyle>;
  /** Style override for the container. Prefer `className`. */
  style?: StyleProp<ViewStyle>;
  /**
   * The button's transient state. `loading` collapses the content to a spinner
   * and `success` replaces it with a tinted confirmation. Both ignore `icon`,
   * `rightIcon` and the language of the label, because the control is no longer
   * offering an action.
   */
  status?: ButtonStatus;
  /** Optional label shown beside the checkmark. Omit for a compact confirmation. */
  successText?: string;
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
  children,
  status = "idle",
  successText,
  ...props
}: ButtonProps) {
  const busy = status !== "idle";
  const leftIconNode = iconPosition === "left" ? icon : undefined;
  const rightIconNode =
    rightIcon ?? (iconPosition === "right" ? icon : undefined);

  return (
    // Full width in every status: a loading spinner must not collapse the pill
    // to a small circle and shift the layout around it.
    <View style={{ width: "100%" }}>
      <GsButton
        className={
          status === "success"
            ? `${BUTTON_BASE} bg-success/15 border-success/25`
            : busy
              ? `${BUTTON_BASE} ${BUSY_VARIANT[variant]}`
              : buttonStyle({ variant })
        }
        style={style}
        isDisabled={disabled || busy}
        {...props}
      >
        {status === "loading" ? (
          <View style={CONTENT_STYLE}>
            <ActivityIndicator size="small" color={SPINNER_COLOR[variant]} />
          </View>
        ) : status === "success" ? (
          <View style={CONTENT_STYLE}>
            <Ionicons name="checkmark-circle" size={18} color={colors.success} />
            {successText ? (
              <ButtonText className="text-sm font-semibold tracking-tight text-success">
                {successText}
              </ButtonText>
            ) : null}
          </View>
        ) : (
          <View style={CONTENT_STYLE}>
            {leftIconNode}
            {/*
              `children` wins over `text` when a caller passes both, and a caller
              that passes only children gets them unstyled rather than wrapped:
              the one such call site needs its own label colour for the disabled
              state, which the adapter's per-variant colour would override.
            */}
            {children ?? (text ? (
              <ButtonText
                className={buttonTextStyle({ parentVariants: { variant } })}
                style={textStyle}
              >
                {text}
              </ButtonText>
            ) : null)}
            {rightIconNode}
          </View>
        )}
      </GsButton>
    </View>
  );
}

export { ButtonSpinner };
