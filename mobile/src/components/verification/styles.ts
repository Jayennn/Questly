import type { ViewStyle } from "react-native";

/**
 * The layout the verification flow is drawn in.
 *
 * ClassNames rather than a `StyleSheet`: the flow is several components — the
 * intro, the two steps, the settled and decided notices — and each of them draws
 * with the same strings. Copying the sheet into each file is how a design drifts
 * by two pixels per screen.
 *
 * `CORNER_ROTATIONS` is the one non-className value: the card frame's four corner
 * brackets are one bracket drawing reused at four angles, and a rotation is a
 * transform rather than a utility these brackets can share.
 */
export const CORNER_ROTATIONS: Record<"tr" | "br" | "bl", ViewStyle> = {
  tr: { transform: [{ rotate: "90deg" }] },
  br: { transform: [{ rotate: "180deg" }] },
  bl: { transform: [{ rotate: "270deg" }] },
};

export const flexClass = "flex-1";

export const titlesClass = "flex-1 gap-1";
export const stepLabelClass = "text-xs text-muted-foreground";

export const progressClass = "w-50 flex-row gap-1.5";
export const segmentClass = "h-1 flex-1 rounded-full bg-border";
export const segmentActiveClass = "bg-primary";

export const heroClass = "items-center gap-4";
export const heroIconClass =
  "h-18 w-18 items-center justify-center rounded-full bg-accent";
export const heroTextClass = "items-center gap-2";
export const heroHeadingClass = "text-center text-foreground";
export const heroBodyClass = "text-center leading-relaxed text-muted-foreground";

export const stepRowClass = "flex-row gap-3";
export const stepNumberClass =
  "h-8 w-8 items-center justify-center rounded-full bg-accent";
export const stepNumberTextClass = "text-sm text-accent-foreground";
export const stepTextClass = "flex-1 gap-0.5";
export const stepTitleClass = "text-foreground";
export const stepBodyClass = "text-muted-foreground";

export const cameraClass = "flex-1 items-center justify-center gap-5 px-5";
/** ID-1 card ratio (85.6 × 54 mm), full width inside the screen margin. */
export const cardFrameClass =
  "aspect-[1.586] w-full overflow-hidden rounded-2xl border-2 border-primary bg-accent";
export const cardFrameFilledClass =
  "aspect-[1.586] w-full overflow-hidden rounded-2xl border border-border bg-secondary";
export const cardPreviewClass = "h-full w-full";
export const cornerClass = "absolute h-6 w-6";
export const cornerHorizontalClass =
  "absolute top-0 right-0 left-0 h-[3px] rounded-sm bg-primary";
export const cornerVerticalClass =
  "absolute top-0 bottom-0 left-0 w-[3px] rounded-sm bg-primary";
export const cornerTLClass = "top-2.5 left-2.5";
export const cornerTRClass = "top-2.5 right-2.5";
export const cornerBRClass = "right-2.5 bottom-2.5";
export const cornerBLClass = "bottom-2.5 left-2.5";

export const hintClass = "w-full max-w-75 items-center gap-1.5";
export const hintTitleClass = "text-center font-medium text-foreground";
export const hintBodyClass = "text-center text-muted-foreground";

export const introClass = "gap-1.5";
export const headingClass = "text-foreground";
export const descriptionClass = "text-muted-foreground";
export const previewClass = "aspect-[1.586] w-full rounded-2xl bg-secondary";
export const fieldsClass = "gap-5";

export const footerClass =
  "gap-2.5 border-t border-border bg-background px-5 pt-3.5";
export const tipsClass = "flex-row flex-wrap gap-2";
export const chipClass =
  "flex-row items-center gap-1.5 rounded-full bg-secondary px-2.5 py-1.5";
export const chipLabelClass = "text-muted-foreground";
export const secondaryClass = "flex-row items-center justify-center gap-1.5 py-2";
export const secondaryLabelClass = "text-sm font-medium text-primary";
export const footerHintClass =
  "text-center text-xs leading-snug text-muted-foreground";

export const statusRowClass = "flex-row items-center justify-between gap-2";
export const statusTitleClass = "shrink text-foreground";
export const statusPillClass = "rounded-full bg-secondary px-2.5 py-1";
export const statusPillTextClass = "text-muted-foreground";
export const dividerClass = "h-px bg-border";
export const recordRowClass = "flex-row justify-between gap-4";
export const recordLabelClass = "text-muted-foreground";
export const recordValueClass =
  "shrink text-right font-medium text-foreground";
export const rejectionClass = "text-destructive";

export const privacyHeadingClass = "text-foreground";
export const privacyBodyClass = "text-muted-foreground";
