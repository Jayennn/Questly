/**
 * The top-up screen's layout, shared by its parts.
 *
 * ClassNames rather than a `StyleSheet`: the screen is a coordinator over the
 * amount panel and the payment view, and both draw with these strings — one
 * module is what keeps them looking like one screen.
 *
 * `amountInputStyle` is the one value that cannot be a className: the browser
 * draws a focus ring around a full-width field, and `outlineWidth` is what
 * removes it. The field takes focus automatically, so that ring is the first
 * thing seen.
 */
export const amountInputStyle = { outlineWidth: 0 } as const;

export const contentContainerClass = "grow px-6 pb-6";

export const headerClass = "flex-row items-center gap-3 py-4";
export const backButtonClass = "h-8 w-8 items-center justify-center";

/**
 * `grow`, not `flex-1`. Tailwind's `flex-1` is `flexBasis: "0%"`, and a percentage
 * basis inside a content-sized column resolves to zero height — the amount field
 * and its hint disappeared behind the pills when this was `flex-1`. `flexGrow`
 * alone lets the section keep its intrinsic height and still take the slack.
 */
export const centerSectionClass = "grow items-center justify-center gap-3";
export const amountInputClass =
  "w-full py-2 text-center text-[40px] font-bold text-foreground";
export const hintClass = "px-4 text-center text-sm text-muted-foreground";

export const bottomSectionClass = "gap-4";

export const pillsRowClass = "flex-row gap-2";
export const pillClass =
  "flex-1 items-center rounded-full border border-border py-2.5";
export const pillActiveClass = "border-primary bg-primary";
export const pillTextClass = "text-sm text-foreground";
export const pillTextActiveClass = "text-primary-foreground";

export const errorClass = "text-center text-sm text-destructive";

export const qrSectionClass =
  "flex-1 items-center justify-center gap-2 pt-2";
export const amountLabelClass = "text-sm text-muted-foreground";
export const qrFrameClass =
  "mt-4 min-h-60 min-w-60 items-center justify-center rounded-3xl bg-secondary p-3";
export const qrImageClass = "h-52 w-52";
export const channelClass =
  "mt-1 text-xs font-semibold tracking-wide text-muted-foreground";
export const qrHintClass =
  "mt-1 px-3 text-center text-sm leading-relaxed text-muted-foreground";

export const sandboxNoteClass =
  "mt-1 flex-row items-start gap-1.5 rounded-xl bg-warning/15 px-3 py-2.5";
export const sandboxTextClass =
  "flex-1 text-xs leading-relaxed text-warning-foreground";

export const waitingClass = "mt-2 flex-row items-center gap-2";
export const waitingTextClass = "text-sm text-primary";

export const paidBoxClass = "items-center gap-2 py-8";
export const paidBodyClass = "px-6 text-center text-sm text-muted-foreground";

export const devButtonClass = "items-center py-3";
export const devTextClass = "text-sm text-muted-foreground underline";
