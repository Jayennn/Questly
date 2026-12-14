import type { ReactNode } from "react";
import {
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
 */
const buttonStyle = tva({
  base: "w-full flex-row items-center justify-center gap-2.5 rounded-full border px-6 py-3.5",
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
  base: "text-sm font-semibold",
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
  ...props
}: ButtonProps) {
  const leftIconNode = iconPosition === "left" ? icon : undefined;
  const rightIconNode =
    rightIcon ?? (iconPosition === "right" ? icon : undefined);

  return (
    <GsButton
      className={buttonStyle({ variant })}
      style={style}
      isDisabled={disabled}
      {...props}
    >
      {leftIconNode}
      {/*
        `children` wins over `text` when a caller passes both, and a caller that
        passes only children gets them unstyled rather than wrapped: the one such
        call site needs its own label colour for the disabled state, which the
        adapter's per-variant colour would override.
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
    </GsButton>
  );
}

export { ButtonSpinner };
