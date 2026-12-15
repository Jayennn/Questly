import { Ionicons } from "@expo/vector-icons";
import { useState } from "react";

import { StatusBlock, SurfaceCard } from "@/components/layout";
import { Box } from "@/components/ui/box";
import { Heading } from "@/components/ui/heading";
import { HStack } from "@/components/ui/hstack";
import { StyledImage } from "@/components/ui/interop";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { CATEGORY_SHORT_LABELS, formatDate } from "@/lib/format";
import {
  buildPublicProfileMetrics,
  formatAverageRating,
} from "@/lib/publicProfile";
import { usePublicProfile } from "@/lib/queries";
import type { PublicReviewItem, PublicWorkHistoryItem } from "@/lib/types";

type ProfileTab = "reviews" | "history";

export interface PublicProfileViewProps {
  userId: string | null | undefined;
  /** Optional applicant pitch shown at top when opened from an applicant card. */
  applicationMessage?: string;
  /** Optional eligibility warning shown when applicant cannot be approved. */
  eligibilityWarning?: string | null;
}

/**
 * Reusable public profile & trust history view.
 *
 * Shared by both `ApplicantProfileSheet` (Quest Giver reviewing a candidate)
 * and `/users/[id]` (viewing a Quest Giver or community member's profile).
 */
export function PublicProfileView({
  userId,
  applicationMessage,
  eligibilityWarning,
}: PublicProfileViewProps) {
  const [tab, setTab] = useState<ProfileTab>("reviews");
  const { data: profile, isPending, error, refetch } = usePublicProfile(userId);

  if (isPending) {
    return <ProfileSkeleton />;
  }

  if (error || !profile) {
    return (
      <StatusBlock
        variant="error"
        inline
        title="Profil tidak dapat dimuat"
        error={error ?? new Error("Profil pengguna tidak ditemukan.")}
        retryLabel="Coba lagi"
        onRetry={() => void refetch()}
      />
    );
  }

  const metrics = buildPublicProfileMetrics(profile);
  const ratingDisplay = formatAverageRating(
    profile.average_rating,
    profile.reviews_count,
  );
  const trustValue = Math.round(Number(profile.trust_score));

  return (
    <VStack className="gap-4">
      {applicationMessage && applicationMessage.trim().length > 0 ? (
        <SurfaceCard variant="accent" className="gap-1.5">
          <HStack className="items-center gap-1.5">
            <Ionicons
              name="chatbubble-ellipses-outline"
              size={15}
              color={colors.primary}
            />
            <Text size="xs" bold className="text-primary">
              Pesan Lamaran
            </Text>
          </HStack>
          <Text size="sm" className="leading-relaxed text-foreground">
            “{applicationMessage.trim()}”
          </Text>
        </SurfaceCard>
      ) : null}

      {eligibilityWarning ? (
        <HStack className="items-start gap-2 rounded-2xl border border-warning/30 bg-warning/15 p-3.5">
          <Ionicons name="warning-outline" size={16} color={colors.warning} />
          <Text size="xs" className="flex-1 leading-relaxed text-foreground">
            {eligibilityWarning}
          </Text>
        </HStack>
      ) : null}

      {/* Identity Header */}
      <SurfaceCard className="items-center gap-3.5">
        <Box className="h-20 w-20">
          {profile.photo_url ? (
            <StyledImage
              source={{ uri: profile.photo_url }}
              className="h-20 w-20 rounded-full border-2 border-primary bg-secondary"
              contentFit="cover"
              accessibilityLabel={`Foto profil ${profile.username}`}
            />
          ) : (
            <Box className="h-20 w-20 items-center justify-center rounded-full border-2 border-primary bg-accent">
              <Text size="2xl" bold className="text-primary">
                {profile.username.slice(0, 1).toUpperCase()}
              </Text>
            </Box>
          )}
          <Box className="absolute -bottom-1 self-center rounded-full border border-background bg-primary px-2 py-0.5">
            <Text size="2xs" bold className="text-primary-foreground">
              Lv.{profile.level}
            </Text>
          </Box>
        </Box>

        <VStack className="items-center gap-1">
          <Heading size="xl" bold className="tracking-tight text-foreground">
            {profile.username}
          </Heading>
          <Text size="xs" className="text-muted-foreground">
            Bergabung sejak {formatDate(profile.created_at)}
          </Text>
        </VStack>

        {/* Badges: KYC Verified, Trust Score, Star Rating */}
        <HStack className="flex-wrap items-center justify-center gap-2">
          {profile.is_verified ? (
            <HStack className="items-center gap-1 rounded-full bg-success/15 px-3 py-1">
              <Ionicons
                name="shield-checkmark"
                size={13}
                color={colors.success}
              />
              <Text size="xs" bold className="text-success">
                Identitas Terverifikasi
              </Text>
            </HStack>
          ) : null}

          <HStack className="items-center gap-1 rounded-full bg-accent px-3 py-1">
            <Ionicons
              name="ribbon-outline"
              size={13}
              color={colors.primary}
            />
            <Text size="xs" bold className="text-primary">
              Trust {trustValue}
            </Text>
          </HStack>

          <HStack className="items-center gap-1 rounded-full bg-secondary px-3 py-1">
            <Ionicons name="star" size={13} color={colors.warning} />
            <Text size="xs" bold className="text-foreground">
              {ratingDisplay}
            </Text>
            {profile.reviews_count > 0 ? (
              <Text size="2xs" className="text-muted-foreground">
                ({profile.reviews_count} ulasan)
              </Text>
            ) : null}
          </HStack>
        </HStack>

        {profile.bio.trim().length > 0 ? (
          <Text
            size="sm"
            className="text-center leading-relaxed text-muted-foreground"
          >
            {profile.bio}
          </Text>
        ) : null}
      </SurfaceCard>

      {/* 3-Column Performance Metrics Grid */}
      <HStack className="gap-2.5">
        {metrics.map((metric) => (
          <VStack
            key={metric.key}
            className="flex-1 items-center gap-1 rounded-2xl border border-border bg-card px-2 py-3.5"
          >
            <Text
              size="md"
              bold
              className="tracking-tight text-primary"
              numberOfLines={1}
            >
              {metric.value}
            </Text>
            <Text
              size="2xs"
              className="text-center text-muted-foreground"
              numberOfLines={1}
            >
              {metric.label}
            </Text>
          </VStack>
        ))}
      </HStack>

      {/* Tabs: Ulasan & Komentar | Riwayat Kerja */}
      <SegmentedControl
        value={tab}
        onChange={setTab}
        fullWidth
        accessibilityLabel="Bagian profil publik"
        options={[
          {
            value: "reviews",
            label: `Ulasan (${profile.reviews_count})`,
          },
          {
            value: "history",
            label: `Riwayat Kerja (${profile.work_history.length})`,
          },
        ]}
      />

      {tab === "reviews" ? (
        profile.reviews.length === 0 ? (
          <StatusBlock
            variant="empty"
            inline
            icon="chatbubble-outline"
            title="Belum ada ulasan"
            body="Pengguna ini belum menerima ulasan dari Quest Giver sebelumnya."
          />
        ) : (
          <VStack className="gap-3">
            {profile.reviews.map((item) => (
              <ReviewCard key={item.id} item={item} />
            ))}
          </VStack>
        )
      ) : profile.work_history.length === 0 ? (
        <StatusBlock
          variant="empty"
          inline
          icon="briefcase-outline"
          title="Belum ada riwayat kerja"
          body="Quest yang berhasil diselesaikan oleh pengguna ini akan tampil di sini."
        />
      ) : (
        <VStack className="gap-2.5">
          {profile.work_history.map((item) => (
            <WorkHistoryCard key={item.id} item={item} />
          ))}
        </VStack>
      )}
    </VStack>
  );
}

function ReviewCard({ item }: { item: PublicReviewItem }) {
  return (
    <SurfaceCard className="gap-2.5">
      <HStack className="items-center justify-between gap-2">
        <HStack className="min-w-0 flex-1 items-center gap-2.5">
          {item.reviewer.photo_url ? (
            <StyledImage
              source={{ uri: item.reviewer.photo_url }}
              className="h-9 w-9 rounded-full bg-secondary"
              contentFit="cover"
            />
          ) : (
            <Box className="h-9 w-9 items-center justify-center rounded-full bg-accent">
              <Text size="xs" bold className="text-primary">
                {item.reviewer.username.slice(0, 1).toUpperCase()}
              </Text>
            </Box>
          )}
          <VStack className="min-w-0 flex-1">
            <Text size="sm" bold className="text-foreground" numberOfLines={1}>
              {item.reviewer.username}
            </Text>
            <Text size="2xs" className="text-muted-foreground" numberOfLines={1}>
              {formatDate(item.created_at)}
            </Text>
          </VStack>
        </HStack>

        <HStack className="shrink-0 items-center gap-1 rounded-full bg-secondary px-2.5 py-1">
          <Ionicons name="star" size={12} color={colors.warning} />
          <Text size="xs" bold className="text-foreground">
            {item.score}/5
          </Text>
        </HStack>
      </HStack>

      {item.review.trim().length > 0 ? (
        <Text size="sm" className="leading-relaxed text-foreground">
          {item.review}
        </Text>
      ) : null}

      <HStack className="items-center gap-1.5 border-t border-border pt-2">
        <Ionicons
          name="pricetag-outline"
          size={12}
          color={colors.textSecondary}
        />
        <Text size="2xs" className="flex-1 text-muted-foreground" numberOfLines={1}>
          {CATEGORY_SHORT_LABELS[item.quest_category]} · {item.quest_title}
        </Text>
      </HStack>
    </SurfaceCard>
  );
}

function WorkHistoryCard({ item }: { item: PublicWorkHistoryItem }) {
  return (
    <SurfaceCard className="flex-row items-center gap-3">
      <Box className="h-10 w-10 shrink-0 items-center justify-center rounded-2xl bg-success/15">
        <Ionicons name="checkmark-done" size={18} color={colors.success} />
      </Box>
      <VStack className="min-w-0 flex-1 gap-0.5">
        <Text size="sm" bold className="text-foreground" numberOfLines={1}>
          {item.title}
        </Text>
        <Text size="xs" className="text-muted-foreground" numberOfLines={1}>
          {CATEGORY_SHORT_LABELS[item.category]} · Selesai{" "}
          {formatDate(item.completed_at)}
        </Text>
      </VStack>
    </SurfaceCard>
  );
}

function ProfileSkeleton() {
  return (
    <VStack className="gap-4">
      <VStack className="items-center gap-3 rounded-2xl border border-border bg-card p-5">
        <Box className="h-20 w-20 rounded-full bg-secondary" />
        <Box className="h-5 w-36 rounded-full bg-secondary" />
        <Box className="h-3.5 w-28 rounded-full bg-secondary" />
        <HStack className="gap-2">
          <Box className="h-6 w-24 rounded-full bg-secondary" />
          <Box className="h-6 w-20 rounded-full bg-secondary" />
        </HStack>
      </VStack>
      <HStack className="gap-2.5">
        <Box className="h-18 flex-1 rounded-2xl bg-secondary" />
        <Box className="h-18 flex-1 rounded-2xl bg-secondary" />
        <Box className="h-18 flex-1 rounded-2xl bg-secondary" />
      </HStack>
      <Box className="h-28 w-full rounded-2xl bg-secondary" />
    </VStack>
  );
}
