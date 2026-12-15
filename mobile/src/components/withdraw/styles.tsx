import { HStack } from "@/components/ui/hstack";
import { Text } from "@/components/ui/text";

/**
 * The withdrawal screen's layout, shared by its parts.
 *
 * ClassNames rather than a `StyleSheet`: the screen is a coordinator over the
 * amount panel, the destination picker and the status view, and each of them
 * draws with these strings. One module rather than one per component is what
 * keeps them looking like one screen.
 *
 * `amountInputStyle` is the one value that cannot be a className: the browser
 * draws a focus ring around a full-width field, and `outlineWidth` is what
 * removes it.
 */
export const amountInputStyle = { outlineWidth: 0 } as const;

export const balanceLineClass = "text-center text-sm text-muted-foreground";

export const centerSectionClass =
  "flex-1 items-center justify-center gap-3 py-3";
export const amountInputClass =
  "w-full py-2 text-center text-[40px] font-bold text-foreground";
export const hintClass = "px-4 text-center text-sm text-muted-foreground";

export const pillsRowClass = "flex-row gap-2";
export const pillClass =
  "flex-1 items-center rounded-full border border-border py-2.5";
export const pillActiveClass = "border-primary bg-primary";
export const pillTextClass = "text-sm text-foreground";
export const pillTextActiveClass = "text-primary-foreground";

export const summaryClass =
  "rounded-2xl border border-border bg-card px-4 py-1";
export const summaryRowClass = "flex-row items-center justify-between py-2";
export const summaryRowTotalClass = "border-t border-border";
export const summaryLabelClass = "text-sm text-muted-foreground";
export const summaryLabelTotalClass = "font-semibold text-foreground";
export const summaryValueClass = "shrink text-right text-sm text-foreground";
export const summaryValueTotalClass = "font-bold";

export const fieldGroupClass = "gap-2";
export const labelClass = "text-xs text-muted-foreground";
export const fieldHintClass = "text-xs text-muted-foreground";

export const destinationNumberClass = "min-w-0 flex-1 tracking-wide text-foreground";
export const addToggleClass = "text-xs font-bold text-primary";

export const statusSectionClass = "items-center gap-2 py-6";
export const statusBodyClass = "px-6 text-center text-sm text-muted-foreground";
export const failureCodeClass = "text-xs tracking-wide text-muted-foreground";

export const sandboxClass = "gap-2";
export const sandboxNoteClass =
  "flex-row items-start gap-2 rounded-2xl bg-warning/15 px-4 py-3";
export const sandboxTextClass =
  "flex-1 text-xs leading-relaxed text-warning-foreground";
export const sandboxActionsClass = "items-center";
export const devButtonClass = "items-center py-2";
export const devTextClass = "text-sm text-muted-foreground underline";

/** One labelled row of the money summary. `total` draws the bold last line. */
export function SummaryRow({
  label,
  value,
  total = false,
}: {
  label: string;
  value: string;
  total?: boolean;
}) {
  return (
    <HStack
      className={
        total ? `${summaryRowClass} ${summaryRowTotalClass}` : summaryRowClass
      }
    >
      <Text
        size="sm"
        className={
          total
            ? `${summaryLabelClass} ${summaryLabelTotalClass}`
            : summaryLabelClass
        }
      >
        {label}
      </Text>
      <Text
        size="sm"
        className={
          total
            ? `${summaryValueClass} ${summaryValueTotalClass}`
            : summaryValueClass
        }
      >
        {value}
      </Text>
    </HStack>
  );
}
