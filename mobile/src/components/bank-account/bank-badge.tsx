import { Box } from "@/components/ui/box";
import { Text } from "@/components/ui/text";

/**
 * A bank's mark: its code in a tinted circle.
 *
 * Letters, not a logo file. The platform has no licensed bank logos, and a
 * downloaded approximation is a brand shown without permission — the code is
 * what a person reads on a statement anyway. The circle is the same
 * `primaryLight` chip the profile avatar and navigation icons use, so the card
 * belongs to this app rather than to a bank's brand guidelines.
 */
export function BankBadge({ code }: { code: string }) {
  // The circle is fixed so every row lines up. `adjustsFontSizeToFit` is
  // iOS-only, so a long code would otherwise truncate to "DAN,…" on web and
  // Android; the size steps down by length instead. Measured, not guessed: at
  // 8.5px "DANAMON" is 2px wider than the circle's inner width and ellipsises;
  // 8px leaves a margin.
  const size =
    code.length > 5
      ? "text-[8px]"
      : code.length === 5
        ? "text-[10px]"
        : "text-[11px]";

  return (
    <Box className="h-13 w-13 items-center justify-center rounded-full bg-primary/10 px-1">
      <Text
        className={`font-bold tracking-tight text-primary ${size}`}
        numberOfLines={1}
      >
        {code}
      </Text>
    </Box>
  );
}
