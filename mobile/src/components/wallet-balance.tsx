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
  onHistory?: () => void;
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
  label = "Available Balance",
  onTopUp,
  onWithdraw,
  onHistory,
}: WalletBalanceProps) {
  return (
    <StyledLinearGradient
      colors={[colors.primaryDark, colors.primary, colors.primaryVariant]}
      locations={[0, 0.55, 1]}
      start={{ x: 0, y: 1 }}
      end={{ x: 0, y: 0 }}
      className="w-full gap-4 rounded-3xl p-5"
    >
      {/* Header: Label & History/Wallet shortcut */}
      <HStack className="items-center justify-between">
        <HStack className="items-center gap-2">
          <Ionicons name="wallet-outline" size={16} color={colors.background} />
          <Text size="sm" className="font-medium text-primary-foreground/85">
            {label}
          </Text>
        </HStack>
        {onHistory ? (
          <Pressable
            onPress={onHistory}
            hitSlop={8}
            accessibilityRole="button"
            accessibilityLabel="Transaction history"
            className="flex-row items-center gap-1 rounded-full bg-background/15 px-3 py-1 active:opacity-75"
          >
            <Ionicons name="receipt-outline" size={13} color={colors.background} />
            <Text size="2xs" bold className="text-primary-foreground">
              Riwayat
            </Text>
          </Pressable>
        ) : null}
      </HStack>

      {/* Main Balance Display */}
      {balanceValue !== undefined ? (
        <RollingNumber
          value={balanceValue}
          format={formatRupiah}
          placeholder={balance}
          size="3xl"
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
          size="3xl"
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
      <HStack className="items-center gap-3 pt-1">
        <Pressable
          className="flex-1 flex-row items-center justify-center gap-2 rounded-2xl bg-background px-4 py-3 active:opacity-85"
          onPress={onTopUp}
          hitSlop={4}
          accessibilityRole="button"
          accessibilityLabel="Isi Saldo"
        >
          <Ionicons
            name="add-circle"
            size={18}
            color={colors.primary}
          />
          <Text size="sm" bold className="text-primary">
            Isi Saldo
          </Text>
        </Pressable>

        <Pressable
          className="flex-1 flex-row items-center justify-center gap-2 rounded-2xl border border-background/40 bg-background/20 px-4 py-3 active:opacity-80"
          onPress={onWithdraw}
          hitSlop={4}
          accessibilityRole="button"
          accessibilityLabel="Tarik Dana"
        >
          <Ionicons name="arrow-up-circle-outline" size={18} color={colors.background} />
          <Text size="sm" bold className="text-primary-foreground">
            Tarik Dana
          </Text>
        </Pressable>
      </HStack>
    </StyledLinearGradient>
  );
}
