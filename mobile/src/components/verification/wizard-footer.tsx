import { SubmitError } from "@/components/feedback";
import { Button } from "@/components/ui/button";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import type { KtpStepAction } from "@/lib/ktpScan";
import { Ionicons } from "@expo/vector-icons";
import { ActivityIndicator } from "react-native";

import {
  footerClass,
  footerHintClass,
  secondaryClass,
  secondaryLabelClass,
} from "./styles";

/**
 * The sticky action bar under the wizard.
 *
 * One primary action at a time, and it follows the scan: take a photo, wait for
 * the read, continue — or, when the card was not readable, retake. The other
 * path always stays one tap away as the secondary, because the OCR read is
 * advisory and must never trap a user whose valid card the model misread.
 */
export function WizardFooter({
  started,
  step,
  photoAction,
  canSubmit,
  submitting,
  cameraError,
  submitError,
  bottomInset,
  onStart,
  onCapture,
  onPickFromLibrary,
  onContinue,
  onSubmit,
}: {
  started: boolean;
  step: 1 | 2;
  photoAction: KtpStepAction;
  canSubmit: boolean;
  submitting: boolean;
  cameraError: string | null;
  submitError: string | null;
  bottomInset: number;
  onStart: () => void;
  onCapture: () => void;
  onPickFromLibrary: () => void;
  onContinue: () => void;
  onSubmit: () => void;
}) {
  return (
    <VStack
      className={footerClass}
      style={{ paddingBottom: Math.max(bottomInset, 16) }}
    >
      {!started ? (
        <>
          <Text size="xs" className={footerHintClass}>
            Siapkan e-KTP kamu sebelum memulai.
          </Text>
          <Button
            text="Mulai verifikasi"
            onPress={onStart}
            accessibilityLabel="Mulai verifikasi"
          />
        </>
      ) : step === 1 ? (
        <PhotoActions
          action={photoAction}
          onCapture={onCapture}
          onPickFromLibrary={onPickFromLibrary}
          onContinue={onContinue}
        />
      ) : (
        <>
          <Button
            text={submitting ? "Mengirim..." : "Kirim untuk ditinjau"}
            disabled={!canSubmit}
            onPress={onSubmit}
            accessibilityLabel="Kirim untuk ditinjau"
            icon={
              submitting ? (
                <ActivityIndicator color={colors.background} />
              ) : (
                <Ionicons
                  name="shield-checkmark"
                  size={18}
                  color={colors.background}
                />
              )
            }
          />
          <Secondary
            icon="camera-outline"
            label="Ambil ulang foto"
            onPress={onCapture}
            disabled={submitting}
          />
          <Text size="xs" className={footerHintClass}>
            Peninjauan memerlukan 1–2 hari kerja.
          </Text>
        </>
      )}

      {cameraError ? <SubmitError message={cameraError} /> : null}
      {step === 2 && submitError ? <SubmitError message={submitError} /> : null}
    </VStack>
  );
}

function PhotoActions({
  action,
  onCapture,
  onPickFromLibrary,
  onContinue,
}: {
  action: KtpStepAction;
  onCapture: () => void;
  onPickFromLibrary: () => void;
  onContinue: () => void;
}) {
  const forward = (
    <Ionicons name="arrow-forward" size={16} color={colors.background} />
  );

  switch (action) {
    case "capture":
      return (
        <>
          <Button
            text="Ambil foto e-KTP"
            onPress={onCapture}
            accessibilityLabel="Ambil foto e-KTP"
            icon={<Ionicons name="camera" size={20} color={colors.background} />}
          />
          {/*
            The gallery stays one tap away: a simulator, a desktop build, or a
            phone with a refused camera permission has no other way to supply
            the photograph.
          */}
          <Secondary
            icon="images-outline"
            label="Pilih dari galeri"
            onPress={onPickFromLibrary}
          />
        </>
      );
    case "processing":
      return (
        <>
          <Button
            text="Memproses e-KTP..."
            disabled
            onPress={() => undefined}
            accessibilityLabel="Memproses e-KTP"
            icon={<ActivityIndicator color={colors.background} />}
          />
          <Secondary
            icon="camera-outline"
            label="Ambil ulang foto"
            onPress={onCapture}
            disabled
          />
        </>
      );
    case "retake":
      return (
        <>
          <Button
            text="Ambil Ulang Foto"
            onPress={onCapture}
            accessibilityLabel="Ambil ulang foto"
            icon={
              <Ionicons
                name="camera-reverse"
                size={20}
                color={colors.background}
              />
            }
          />
          <Secondary
            icon="create-outline"
            label="Lanjut & isi data manual"
            onPress={onContinue}
          />
        </>
      );
    case "continue":
      return (
        <>
          <Button
            text="Lanjutkan ke Konfirmasi"
            onPress={onContinue}
            accessibilityLabel="Lanjutkan ke konfirmasi"
            rightIcon={forward}
          />
          <Secondary
            icon="camera-outline"
            label="Ambil ulang foto"
            onPress={onCapture}
          />
        </>
      );
  }
}

function Secondary({
  icon,
  label,
  onPress,
  disabled = false,
}: {
  icon: keyof typeof Ionicons.glyphMap;
  label: string;
  onPress: () => void;
  disabled?: boolean;
}) {
  return (
    <Pressable
      className={`${secondaryClass} ${disabled ? "opacity-40" : ""}`}
      onPress={onPress}
      disabled={disabled}
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ disabled }}
    >
      <Ionicons name={icon} size={16} color={colors.primary} />
      <Text size="sm" className={secondaryLabelClass}>
        {label}
      </Text>
    </Pressable>
  );
}
