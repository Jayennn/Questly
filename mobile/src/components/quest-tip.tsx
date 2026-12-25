import { Ionicons } from "@expo/vector-icons";
import { useCallback, useState } from "react";
import { ActivityIndicator, ScrollView } from "react-native";

import { AppBottomSheet } from "@/components/ui/app-bottom-sheet";
import { Button } from "@/components/ui/button";
import { HStack } from "@/components/ui/hstack";
import { Input } from "@/components/ui/input";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { formatRupiah } from "@/lib/format";
import { useSendTip, useWallet } from "@/lib/queries";
import { showTip, tipError } from "@/lib/tips";
import type { Quest } from "@/lib/types";

const presets = [5000, 10000, 20000, 50000];

export function QuestTip({ quest }: { quest: Quest }) {
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  if (!showTip(quest)) return null;

  return (
    <>
      {quest.tip_amount ? (
        <HStack className="items-center gap-1.5 self-start rounded-full bg-accent px-3 py-2">
          <Ionicons name="checkmark-circle" size={16} color={colors.primary} />
          <Text size="sm" bold className="text-primary">
            Tipped {formatRupiah(quest.tip_amount)}
          </Text>
        </HStack>
      ) : (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Leave a Tip"
          className="flex-row items-center justify-center gap-2 rounded-full bg-accent px-4 py-3 active:opacity-75"
          onPress={() => setOpen(true)}
        >
          <Ionicons name="gift-outline" size={18} color={colors.primary} />
          <Text bold className="text-primary">Leave a Tip</Text>
        </Pressable>
      )}
      {open && <TipSheet quest={quest} close={close} />}
    </>
  );
}

function TipSheet({ quest, close }: { quest: Quest; close: () => void }) {
  const wallet = useWallet();
  const send = useSendTip(quest.id);
  const [value, setValue] = useState("");
  const [note, setNote] = useState("");
  const balance = Number(wallet.data?.available_balance);
  const error = tipError(value, balance);
  const sent = send.data?.amount ?? quest.tip_amount;
  const busy = send.isPending;

  return (
    <AppBottomSheet
      visible
      fullHeight={false}
      title={sent ? "Tip terkirim" : "Leave a Tip"}
      subtitle={quest.title}
      onClose={close}
    >
      <ScrollView keyboardShouldPersistTaps="handled">
        <VStack className="gap-4 px-5 pb-5">
          {sent ? (
            <>
              <Ionicons name="checkmark-circle" color={colors.primary} size={42} />
              <Text accessibilityLiveRegion="polite">
                Tip {formatRupiah(sent)} sudah masuk ke dompet Adventurer.
              </Text>
              <Button text="Selesai" onPress={close} />
            </>
          ) : wallet.isPending ? (
            <ActivityIndicator color={colors.primary} />
          ) : wallet.isError ? (
            <>
              <Text>{describeError(wallet.error)}</Text>
              <Button text="Coba lagi" onPress={() => void wallet.refetch()} />
            </>
          ) : (
            <>
              <HStack className="items-center justify-between">
                <Text className="text-muted-foreground">Saldo tersedia</Text>
                <Text bold>{formatRupiah(balance)}</Text>
              </HStack>
              <HStack className="flex-wrap gap-2">
                {presets.map((amount) => {
                  const selected = value === String(amount);
                  return (
                    <Pressable
                      key={amount}
                      disabled={busy}
                      accessibilityRole="button"
                      accessibilityState={{ selected }}
                      className={`grow items-center rounded-full border px-3 py-2.5 ${
                        selected ? "border-primary bg-accent" : "border-border"
                      }`}
                      onPress={() => {
                        send.reset();
                        setValue(String(amount));
                      }}
                    >
                      <Text size="sm" bold className={selected ? "text-primary" : "text-foreground"}>
                        {formatRupiah(amount)}
                      </Text>
                    </Pressable>
                  );
                })}
              </HStack>
              <Input
                label="Nominal tip (Rp)"
                placeholder="Masukkan nominal lain"
                keyboardType="number-pad"
                value={value}
                onChangeText={(text) => {
                  send.reset();
                  setValue(text);
                }}
                editable={!busy}
                error={value ? error : undefined}
              />
              <Input
                label="Ucapan terima kasih (opsional)"
                placeholder="Terima kasih sudah membantu!"
                editable={!busy}
                value={note}
                maxLength={200}
                onChangeText={setNote}
              />
              <Text size="sm" className="text-muted-foreground">
                Adventurer menerima seluruh tip. Tip hanya bisa dikirim sekali dan tidak mengonfirmasi quest.
              </Text>
              {send.isError && <Text className="text-destructive">{describeError(send.error)}</Text>}
              <Button
                disabled={busy || !!error || !Number.isFinite(balance)}
                status={busy ? "loading" : "idle"}
                text={error ? "Kirim tip" : `Kirim tip ${formatRupiah(Number(value))}`}
                onPress={() => send.mutate({ amount: Number(value), note: note.trim() })}
              />
            </>
          )}
        </VStack>
      </ScrollView>
    </AppBottomSheet>
  );
}
