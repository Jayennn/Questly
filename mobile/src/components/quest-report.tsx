import { Ionicons } from "@expo/vector-icons";
import { useState } from "react";
import { ActivityIndicator } from "react-native";

import { SubmitError } from "@/components/feedback";
import { Box } from "@/components/ui/box";
import { Button } from "@/components/ui/button";
import { HStack } from "@/components/ui/hstack";
import { Input } from "@/components/ui/input";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { useReportQuest, type ReportCategory } from "@/lib/queries";
import type { Quest } from "@/lib/types";

const MIN_REASON_LENGTH = 10;
const MAX_REASON_LENGTH = 1000;

const REPORT_CATEGORIES: { value: ReportCategory; label: string }[] = [
  { value: "false_information", label: "Data tidak sesuai" },
  { value: "fraud", label: "Penipuan" },
  { value: "prohibited_content", label: "Konten terlarang" },
  { value: "spam", label: "Spam" },
  { value: "harassment", label: "Pelecehan" },
  { value: "other", label: "Lainnya" },
];

/**
 * Inline quest report form (E-41: `POST /api/v1/reports/`) for Adventurers and
 * non-owner viewers who spot suspicious, inaccurate, or prohibited quest data.
 *
 * Rendered inline inside `QuestDetailSheet` rather than in a `<Modal>` so it
 * never collides with Android's Material3 `ModalBottomSheet` window.
 */
export function QuestReportSection({ quest }: { quest: Quest }) {
  const report = useReportQuest(quest.id);
  const [open, setOpen] = useState(false);
  const [category, setCategory] = useState<ReportCategory>("false_information");
  const [reason, setReason] = useState("");

  // Quest Givers manage their own quest; reporting is for Adventurers/viewers.
  if (quest.my_role === "quest_giver") {
    return null;
  }

  const trimmed = reason.trim();
  const canSubmit =
    trimmed.length >= MIN_REASON_LENGTH &&
    trimmed.length <= MAX_REASON_LENGTH &&
    !report.isPending;

  if (report.isSuccess) {
    return (
      <HStack className="items-center gap-2 rounded-2xl border border-success/25 bg-success/10 p-3.5">
        <Ionicons name="checkmark-circle" size={16} color={colors.success} />
        <Text size="xs" className="flex-1 leading-snug text-foreground">
          Laporan terkirim. Admin akan meninjau quest ini.
        </Text>
      </HStack>
    );
  }

  if (!open) {
    return (
      <Pressable
        onPress={() => setOpen(true)}
        accessibilityRole="button"
        accessibilityLabel="Report suspicious quest"
        className="flex-row items-center justify-center gap-1.5 rounded-2xl border border-border bg-muted/40 py-2.5"
      >
        <Ionicons name="flag-outline" size={14} color={colors.textTertiary} />
        <Text size="xs" className="font-medium text-tertiary-foreground">
          Laporkan quest jika ada data yang aneh
        </Text>
      </Pressable>
    );
  }

  return (
    <VStack className="gap-2.5 rounded-2xl border border-border bg-muted/40 p-4">
      <HStack className="items-center justify-between">
        <HStack className="items-center gap-1.5">
          <Ionicons name="flag" size={14} color={colors.error} />
          <Text size="sm" bold className="text-foreground">
            Laporkan quest
          </Text>
        </HStack>
        <Pressable
          onPress={() => {
            setOpen(false);
            report.reset();
          }}
          hitSlop={8}
          accessibilityRole="button"
          accessibilityLabel="Close report form"
        >
          <Ionicons name="close" size={18} color={colors.textTertiary} />
        </Pressable>
      </HStack>

      <Text size="xs" className="leading-snug text-tertiary-foreground">
        Pilih alasan laporan dan jelaskan bagian yang mencurigakan atau tidak
        sesuai.
      </Text>

      <HStack className="flex-wrap gap-1.5">
        {REPORT_CATEGORIES.map((item) => {
          const active = category === item.value;
          return (
            <Pressable
              key={item.value}
              onPress={() => setCategory(item.value)}
              disabled={report.isPending}
              accessibilityRole="button"
              accessibilityState={{ selected: active }}
              className={`rounded-full border px-3 py-1.5 ${
                active
                  ? "border-primary bg-primary"
                  : "border-border bg-background"
              }`}
            >
              <Text
                size="2xs"
                bold
                className={
                  active ? "text-primary-foreground" : "text-tertiary-foreground"
                }
              >
                {item.label}
              </Text>
            </Pressable>
          );
        })}
      </HStack>

      <Input
        value={reason}
        onChangeText={setReason}
        placeholder={`Jelaskan masalahnya (min. ${MIN_REASON_LENGTH} karakter)`}
        multiline
        maxLength={MAX_REASON_LENGTH}
        editable={!report.isPending}
        accessibilityLabel="Report reason"
        textAlignVertical="top"
        className="flex-1 text-[13px] leading-snug text-foreground placeholder:text-muted-foreground"
        inputContainerStyle={{
          minHeight: 76,
          height: "auto",
          alignItems: "flex-start",
          borderRadius: 14,
          paddingVertical: 10,
        }}
      />
      <Text size="2xs" className="self-end text-tertiary-foreground">
        {trimmed.length}/{MAX_REASON_LENGTH}
      </Text>

      {report.error ? (
        <SubmitError message={describeError(report.error)} />
      ) : null}

      <HStack className="gap-2">
        <Box className="flex-1">
          <Button
            text="Batal"
            variant="outline"
            disabled={report.isPending}
            onPress={() => {
              setOpen(false);
              report.reset();
            }}
          />
        </Box>
        <Box className="flex-1">
          <Button
            text={report.isPending ? undefined : "Kirim laporan"}
            disabled={!canSubmit}
            onPress={() => report.mutate({ category, reason: trimmed })}
            icon={
              report.isPending ? (
                <ActivityIndicator color={colors.background} />
              ) : undefined
            }
          />
        </Box>
      </HStack>
    </VStack>
  );
}
