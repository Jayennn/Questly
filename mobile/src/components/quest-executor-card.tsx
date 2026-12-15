import { Ionicons } from "@expo/vector-icons";
import { useState } from "react";
import { ScrollView } from "react-native";

import { PublicProfileView } from "@/components/public-profile-view";
import { AppBottomSheet } from "@/components/ui/app-bottom-sheet";
import { Box } from "@/components/ui/box";
import { HStack } from "@/components/ui/hstack";
import { StyledImage } from "@/components/ui/interop";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import {
  formatAcceptedAgo,
  isQuestOverdue,
  MISSION_PROGRESS_STAGES,
  missionProgressStep,
  shouldShowExecutorCard,
} from "@/lib/executorTracker";
import { formatRemaining, formatRupiah } from "@/lib/format";
import type { Quest } from "@/lib/types";

/**
 * Prominent "Pelaksana Quest" card & 4-stage mission progress tracker rendered
 * inside `QuestDetailSheet` for the Quest Giver once an Adventurer is accepted.
 *
 * Tapping the executor row opens `PublicProfileView` inside `AppBottomSheet` so
 * the Quest Giver can inspect the executor's Trust Score, work history, and
 * reviews at any point during execution.
 */
export function QuestExecutorCard({ quest }: { quest: Quest }) {
  const [profileOpen, setProfileOpen] = useState(false);
  const [now] = useState(() => Date.now());

  if (!shouldShowExecutorCard(quest) || !quest.assigned_applicant) {
    return null;
  }

  const executor = quest.assigned_applicant;
  const activeStep = missionProgressStep(quest.status) ?? 0;
  const overdue = isQuestOverdue(quest, now);
  const escrowSettled = quest.status === "paid";
  const suspended = Boolean(quest.is_participant_suspended);

  const stageHint =
    quest.status === "accepted"
      ? quest.can_reassign
        ? "Menunggu pelaksana memulai misi. Kamu masih dapat mengganti pelamar dalam masa tenggang 15 menit di bagian bawah."
        : "Pelaksana sudah diterima dan bersiap memulai misi."
      : quest.status === "in_progress"
        ? overdue
          ? "Tenggat pengerjaan sudah terlewati. Hubungi bantuan atau laporkan kendala jika pelaksana tidak merespons."
          : "Misi sedang dikerjakan. Pantau tenggat waktu hingga bukti pekerjaan diunggah."
        : quest.status === "completed"
          ? "Bukti pekerjaan sudah diunggah — silakan tinjau bukti & rilis dana escrow di bagian bawah."
          : "Misi selesai dan dana escrow telah dirilis ke pelaksana.";

  return (
    <VStack className="gap-3.5 rounded-3xl border border-primary/25 bg-accent/60 p-4">
      {/* Header + Escrow Pill */}
      <HStack className="items-center justify-between gap-2">
        <HStack className="items-center gap-2">
          <Ionicons name="person-circle" size={18} color={colors.primary} />
          <Text size="sm" bold className="text-foreground">
            Pelaksana Quest
          </Text>
        </HStack>

        <HStack
          className={`items-center gap-1 rounded-full px-2.5 py-1 ${
            escrowSettled ? "bg-success/15" : "bg-background"
          }`}
        >
          <Ionicons
            name={escrowSettled ? "checkmark-circle" : "lock-closed"}
            size={12}
            color={escrowSettled ? colors.success : colors.primary}
          />
          <Text
            size="2xs"
            bold
            className={escrowSettled ? "text-success" : "text-primary"}
          >
            {escrowSettled ? "Dirilis" : "Escrow"}{" "}
            {formatRupiah(quest.payment_amount)}
          </Text>
        </HStack>
      </HStack>

      {/* Moderation Banner when assigned executor is suspended */}
      {suspended ? (
        <HStack className="items-start gap-2.5 rounded-2xl border border-warning/35 bg-warning/15 p-3.5">
          <Ionicons name="warning" size={18} color={colors.warning} />
          <VStack className="flex-1 gap-0.5">
            <Text size="xs" bold className="text-foreground">
              Akun Pelaksana Sedang Ditangguhkan
            </Text>
            <Text size="xs" className="leading-relaxed text-muted-foreground">
              Dana escrow tetap aman. Kamu dapat menunggu keputusan admin atau
              langsung melepas pelaksana di tombol bawah untuk mencari
              pengganti.
            </Text>
          </VStack>
        </HStack>
      ) : null}

      {/* Tappable Executor Profile Card */}
      <Pressable
        onPress={() => setProfileOpen(true)}
        className="flex-row items-center gap-3 rounded-2xl border border-border bg-background p-3 active:opacity-80"
        accessibilityRole="button"
        accessibilityLabel={`Lihat profil pelaksana ${executor.username}`}
      >
        {executor.photo_url ? (
          <StyledImage
            source={{ uri: executor.photo_url }}
            className="h-11 w-11 rounded-full bg-secondary"
            contentFit="cover"
          />
        ) : (
          <Box className="h-11 w-11 items-center justify-center rounded-full bg-accent">
            <Text size="md" bold className="text-primary">
              {executor.username.slice(0, 1).toUpperCase()}
            </Text>
          </Box>
        )}

        <VStack className="min-w-0 flex-1 gap-0.5">
          <HStack className="items-center gap-1.5">
            <Text size="sm" bold className="text-foreground" numberOfLines={1}>
              @{executor.username}
            </Text>
            {executor.is_verified ? (
              <Ionicons
                name="shield-checkmark"
                size={14}
                color={colors.success}
              />
            ) : null}
            {suspended ? (
              <Box className="rounded-full bg-destructive/15 px-2 py-0.5">
                <Text size="2xs" bold className="text-destructive">
                  Ditangguhkan
                </Text>
              </Box>
            ) : null}
          </HStack>
          <Text size="2xs" className="text-muted-foreground">
            Trust Score {Math.round(Number(executor.trust_score))}
            {executor.accepted_at
              ? ` · Diterima · ${formatAcceptedAgo(executor.accepted_at, now)}`
              : ""}
          </Text>
          <Text size="2xs" bold className="text-primary">
            Lihat profil & rekam jejak →
          </Text>
        </VStack>

        <Ionicons
          name="chevron-forward"
          size={16}
          color={colors.textTertiary}
        />
      </Pressable>

      {/* 4-Stage Mission Progress Stepper */}
      <VStack className="gap-2 rounded-2xl border border-border bg-background p-3.5">
        <HStack className="items-center justify-between gap-2">
          <Text size="xs" bold className="text-foreground">
            Progres Misi
          </Text>
          {quest.status === "accepted" || quest.status === "in_progress" ? (
            <HStack className="items-center gap-1">
              <Ionicons
                name={overdue ? "alert-circle" : "time-outline"}
                size={13}
                color={overdue ? colors.error : colors.primary}
              />
              <Text
                size="2xs"
                bold
                className={overdue ? "text-destructive" : "text-primary"}
              >
                {overdue
                  ? "Melewati tenggat"
                  : `Sisa ${formatRemaining(quest.expires_at)}`}
              </Text>
            </HStack>
          ) : null}
        </HStack>

        <HStack className="items-start justify-between gap-1 pt-1">
          {MISSION_PROGRESS_STAGES.map((stage, index) => {
            const completed = index < activeStep || quest.status === "paid";
            const current = index === activeStep && quest.status !== "paid";
            return (
              <VStack key={stage.key} className="flex-1 items-center gap-1.5">
                <HStack className="w-full items-center">
                  <Box
                    className={`h-0.5 flex-1 ${
                      index === 0
                        ? "bg-transparent"
                        : index <= activeStep
                          ? "bg-primary"
                          : "bg-border"
                    }`}
                  />
                  <Box
                    className={`h-5 w-5 items-center justify-center rounded-full ${
                      completed
                        ? "bg-success"
                        : current
                          ? "bg-primary"
                          : "bg-secondary"
                    }`}
                  >
                    {completed ? (
                      <Ionicons
                        name="checkmark"
                        size={12}
                        color={colors.background}
                      />
                    ) : (
                      <Box
                        className={`h-2 w-2 rounded-full ${
                          current ? "bg-background" : "bg-muted-foreground/40"
                        }`}
                      />
                    )}
                  </Box>
                  <Box
                    className={`h-0.5 flex-1 ${
                      index === MISSION_PROGRESS_STAGES.length - 1
                        ? "bg-transparent"
                        : index < activeStep
                          ? "bg-primary"
                          : "bg-border"
                    }`}
                  />
                </HStack>
                <Text
                  size="2xs"
                  bold={current || completed}
                  className={`text-center leading-tight ${
                    current
                      ? "text-primary"
                      : completed
                        ? "text-foreground"
                        : "text-muted-foreground"
                  }`}
                >
                  {stage.label}
                </Text>
              </VStack>
            );
          })}
        </HStack>

        <Text size="xs" className="pt-1 leading-relaxed text-muted-foreground">
          {stageHint}
        </Text>
      </VStack>

      <AppBottomSheet
        visible={profileOpen}
        onClose={() => setProfileOpen(false)}
        title="Profil Pelaksana"
        subtitle={`@${executor.username}`}
        closeLabel="Tutup profil pelaksana"
        heightRatio={0.9}
      >
        <ScrollView
          className="flex-1"
          contentContainerClassName="px-5 py-4"
          showsVerticalScrollIndicator={false}
        >
          <PublicProfileView
            userId={executor.id}
            applicationMessage={executor.message}
          />
        </ScrollView>
      </AppBottomSheet>
    </VStack>
  );
}
