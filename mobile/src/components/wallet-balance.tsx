import { HStack } from "@/components/ui/hstack";
import { StyledLinearGradient } from "@/components/ui/interop";
import { Pressable } from "@/components/ui/pressable";
import { RollingNumber } from "@/components/ui/rolling-number";
import { Text } from "@/components/ui/text";
import { colors } from "@/constants/theme";
import { formatRupiah } from "@/lib/format";
import { Ionicons } from "@expo/vector-icons";

export interface WalletBalanceProps {
  /** Required: a fabricated placeholder amount is worse than an em dash. */
  balance: string;
  /**
   * The numeric balance, when it is known. Supplying it lets the digits roll;
   * leave it undefined to keep a plain formatted string. `null` means the read
   * has not produced a number, so `balance` is shown as the placeholder.
   */
  balanceValue?: number | null;
  label?: string;
  onTopUp?: () => void;
  onWithdraw?: () => void;
}

/**
 * The balance card.
 *
 * The gradient is the one place in the app that paints its own background rather
 * than taking a token: `LinearGradient` needs the stops as a prop, not a
 * className. Its two stops are `colors.primary` and `colors.primaryVariant`, so
 * it still follows the palette — and everything on top of it is a semantic token
 * (`text-primary-foreground`), which is what keeps the card readable if the
 * brand blue ever changes.
 */
export function WalletBalance({
  balance,
  balanceValue,
  label = "Balance",
  onTopUp,
  onWithdraw,
}: WalletBalanceProps) {
  return (
    <StyledLinearGradient
      colors={[colors.primaryDark, colors.primary, colors.primaryVariant]}
      locations={[0, 0.55, 1]}
      start={{ x: 0, y: 1 }}
      end={{ x: 0, y: 0 }}
      className="w-full gap-4 rounded-2xl p-5"
    >
      {/* Header: Label & Wallet Icon */}
      <HStack className="items-center justify-between">
        <Text size="xs" className="text-primary-foreground/80">
          {label}
        </Text>
        <Ionicons name="wallet-outline" size={18} color={colors.background} />
      </HStack>

      {/* Main Balance Display */}
      {balanceValue !== undefined ? (
        <RollingNumber
          value={balanceValue}
          format={formatRupiah}
          placeholder={balance}
          size="2xl"
          bold
          className="tracking-tight text-primary-foreground"
          accessibilityLabel={
            balanceValue !== null && Number.isFinite(balanceValue)
              ? `Balance ${formatRupiah(balanceValue)}`
              : "Balance unavailable"
          }
        />
      ) : (
        <Text
          size="2xl"
          bold
          className="tracking-tight text-primary-foreground"
          numberOfLines={1}
          adjustsFontSizeToFit
          minimumFontScale={0.7}
        >
          {balance}
        </Text>
      )}

      {/* Actions Row: Isi Saldo & Tarik Dana */}
      <HStack className="flex-wrap items-center gap-2.5">
        <Pressable
          className="flex-row items-center gap-1.5 rounded-full border border-background/35 bg-background/20 px-3.5 py-1.5"
          onPress={onTopUp}
          hitSlop={4}
          accessibilityRole="button"
          accessibilityLabel="Isi Saldo"
        >
          <Ionicons
            name="add-circle-outline"
            size={14}
            color={colors.background}
          />
          <Text size="xs" className="text-primary-foreground">
            Isi Saldo
          </Text>
        </Pressable>

        <Pressable
          className="flex-row items-center gap-1.5 rounded-full border border-background/35 bg-background/20 px-3.5 py-1.5"
          onPress={onWithdraw}
          hitSlop={4}
          accessibilityRole="button"
          accessibilityLabel="Tarik Dana"
        >
          <Ionicons name="arrow-up-outline" size={14} color={colors.background} />
          <Text size="xs" className="text-primary-foreground">
            Tarik Dana
          </Text>
        </Pressable>
      </HStack>
    </StyledLinearGradient>
  );
}
