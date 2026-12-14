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

export const contentContainerClass = "grow gap-3 px-6 pb-6";

export const headerClass = "flex-row items-center gap-3 py-4";
export const backButtonClass = "h-8 w-8 items-center justify-center";

export const balanceLineClass = "text-center text-sm text-muted-foreground";

export const centerSectionClass =
  "flex-1 items-center justify-center gap-3 py-3";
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

export const summaryClass = "rounded-2xl bg-secondary px-4 py-1";
export const summaryRowClass = "flex-row items-center justify-between py-2";
export const summaryRowTotalClass = "border-t border-border";
export const summaryLabelClass = "text-sm text-muted-foreground";
export const summaryLabelTotalClass = "font-semibold text-foreground";
export const summaryValueClass = "shrink text-right text-sm text-foreground";
export const summaryValueTotalClass = "font-bold";

export const fieldGroupClass = "gap-2";
export const labelClass = "text-xs text-muted-foreground";
export const fieldHintClass = "text-xs text-muted-foreground";

export const accountListClass = "gap-2";
export const accountRowClass =
  "flex-row items-center justify-between rounded-2xl border border-border px-4 py-3";
export const accountRowActiveClass = "border-primary bg-primary/10";
export const accountMainClass = "min-w-0 flex-1 gap-0.5";
export const accountBankClass = "text-sm font-semibold text-foreground";
export const accountNumberClass = "text-sm tracking-wide text-foreground";
export const accountHolderClass = "text-xs text-muted-foreground";
export const addToggleClass = "py-1 text-sm font-semibold text-primary";

export const errorClass = "text-center text-sm text-destructive";

export const statusSectionClass = "items-center gap-2 py-6";
export const statusBodyClass = "px-6 text-center text-sm text-muted-foreground";
export const failureCodeClass = "text-xs tracking-wide text-muted-foreground";

export const sandboxClass = "gap-2";
export const sandboxNoteClass =
  "flex-row items-start gap-1.5 rounded-xl bg-warning/15 px-3 py-2.5";
export const sandboxTextClass =
  "flex-1 text-xs leading-relaxed text-warning-foreground";
export const sandboxActionsClass = "items-center";
export const devButtonClass = "items-center py-2";
export const devTextClass = "text-sm text-muted-foreground underline";

export const centeredClass =
  "flex-1 items-center justify-center gap-2.5 px-8";
export const centeredBodyClass =
  "text-center text-sm leading-5 text-muted-foreground";
export const centeredStatusClass = "text-xs text-muted-foreground";
export const centeredButtonClass =
  "mt-2 rounded-full border border-border px-6 py-3";
export const centeredButtonTextClass =
  "text-sm font-semibold text-foreground";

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
