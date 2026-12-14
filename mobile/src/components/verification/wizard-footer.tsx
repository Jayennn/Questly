import { Button } from "@/components/ui/button";
import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { Ionicons } from "@expo/vector-icons";
import { ActivityIndicator } from "react-native";

import {
  chipClass,
  chipLabelClass,
  errorClass,
  footerClass,
  footerHintClass,
  secondaryClass,
  secondaryLabelClass,
  tipsClass,
} from "./styles";

/**
 * The action bar under the wizard.
 *
 * One primary action at a time. Before a photograph the camera is the primary and
 * the gallery the fallback; after one, continuing is primary and retaking is the
 * fallback. Stacking three full-width buttons would make the next step look
 * optional — which is why the branches are here rather than in the screen.
 */
export function WizardFooter({
  started,
  step,
  hasDocument,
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
  hasDocument: boolean;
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
      style={{ paddingBottom: Math.max(bottomInset, 20) }}
    >
      {!started ? (
        <>
          <Text size="xs" className={footerHintClass}>
            Have your e-KTP ready before you start.
          </Text>

          <Button
            text="Mulai verifikasi"
            onPress={onStart}
            accessibilityRole="button"
            accessibilityLabel="Mulai verifikasi"
          />
        </>
      ) : step === 1 ? (
        <>
          <HStack className={tipsClass}>
            {["No glare", "Not expired", "Not a photocopy"].map((tip) => (
              <HStack key={tip} className={chipClass}>
                <Ionicons
                  name="checkmark-circle"
                  size={12}
                  color={colors.success}
                />
                <Text size="xs" className={chipLabelClass}>
                  {tip}
                </Text>
              </HStack>
            ))}
          </HStack>

          {hasDocument ? (
            <>
              <Button
                text="Lanjutkan"
                onPress={onContinue}
                accessibilityRole="button"
                accessibilityLabel="Continue to details"
                rightIcon={
                  <Ionicons
                    name="arrow-forward"
                    size={16}
                    color={colors.background}
                  />
                }
              />

              <Pressable
                className={secondaryClass}
                onPress={onCapture}
                accessibilityRole="button"
                accessibilityLabel="Ambil ulang foto"
              >
                <Ionicons
                  name="camera-outline"
                  size={16}
                  color={colors.primary}
                />
                <Text size="sm" className={secondaryLabelClass}>
                  Ambil ulang foto
                </Text>
              </Pressable>
            </>
          ) : (
            <>
              <Button
                text="Ambil foto"
                onPress={onCapture}
                accessibilityRole="button"
                accessibilityLabel="Ambil foto"
                icon={
                  <Ionicons name="camera" size={20} color={colors.background} />
                }
              />

              {/*
                The gallery stays one tap away: a simulator, a desktop build, or a
                phone with a refused camera permission has no other way to supply
                the photograph.
              */}
              <Pressable
                className={secondaryClass}
                onPress={onPickFromLibrary}
                accessibilityRole="button"
                accessibilityLabel="Pilih dari galeri"
              >
                <Text size="sm" className={secondaryLabelClass}>
                  Pilih dari galeri
                </Text>
              </Pressable>
            </>
          )}

          {cameraError ? (
            <Text size="sm" className={errorClass}>
              {cameraError}
            </Text>
          ) : null}
        </>
      ) : (
        <>
          <Text size="xs" className={footerHintClass}>
            Review takes 1-2 business days.
          </Text>

          <Button
            text={submitting ? undefined : "Kirim untuk ditinjau"}
            disabled={!canSubmit}
            onPress={onSubmit}
            accessibilityRole="button"
            accessibilityLabel="Kirim untuk ditinjau"
            icon={
              submitting ? (
                <ActivityIndicator color="white" />
              ) : undefined
            }
          />

          {submitError ? (
            <Text size="sm" className={errorClass}>
              {submitError}
            </Text>
          ) : null}
        </>
      )}
    </VStack>
  );
}
