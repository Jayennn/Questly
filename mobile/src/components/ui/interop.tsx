import { LinearGradient } from "expo-linear-gradient";
import { Image } from "expo-image";
import { styled } from "nativewind";

/**
 * `className` for the two third-party components the app paints with.
 *
 * React Native's CSS interop rewrites imports of `react-native` itself, so a
 * `View` accepts `className` and a `LinearGradient` does not: it would be handed
 * a prop it does not read and render unstyled, without an error. `styled()`
 * maps `className` onto `style` for a component that takes one, which is the
 * documented interop path.
 *
 * These live in one module because both are used in several screens, and two
 * `styled()` calls for the same component would be two identity-different
 * components in the tree for no reason.
 */
export const StyledLinearGradient = styled(LinearGradient, {
  className: "style",
}) as typeof LinearGradient & { className?: string };

export const StyledImage = styled(Image, {
  className: "style",
}) as typeof Image & { className?: string };
