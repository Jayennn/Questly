import { Ionicons } from "@expo/vector-icons";
import { ActivityIndicator, Pressable, Text, View } from "react-native";

import { BLUE, styles } from "./styles";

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
    <View style={[styles.footer, { paddingBottom: Math.max(bottomInset, 20) }]}>
      {!started ? (
        <>
          <Text style={styles.footerHint}>
            Have your e-KTP ready before you start.
          </Text>

          <Pressable
            style={styles.primary}
            onPress={onStart}
            accessibilityRole="button"
            accessibilityLabel="Mulai verifikasi"
          >
            <Text style={styles.primaryLabel}>Mulai verifikasi</Text>
          </Pressable>
        </>
      ) : step === 1 ? (
        <>
          <View style={styles.tips}>
            {["No glare", "Not expired", "Not a photocopy"].map((tip) => (
              <View key={tip} style={styles.chip}>
                <Ionicons name="checkmark-circle" size={12} color="#5ad18b" />
                <Text style={styles.chipLabel}>{tip}</Text>
              </View>
            ))}
          </View>

          {hasDocument ? (
            <>
              <Pressable
                style={styles.primary}
                onPress={onContinue}
                accessibilityRole="button"
                accessibilityLabel="Continue to details"
              >
                <Text style={styles.primaryLabel}>Lanjutkan</Text>
                <Ionicons name="arrow-forward" size={16} color="#ffffff" />
              </Pressable>

              <Pressable
                style={styles.secondary}
                onPress={onCapture}
                accessibilityRole="button"
                accessibilityLabel="Ambil ulang foto"
              >
                <Ionicons name="camera-outline" size={16} color={BLUE} />
                <Text style={styles.secondaryLabel}>Ambil ulang foto</Text>
              </Pressable>
            </>
          ) : (
            <>
              <Pressable
                style={styles.primary}
                onPress={onCapture}
                accessibilityRole="button"
                accessibilityLabel="Ambil foto"
              >
                <Ionicons name="camera" size={20} color="#ffffff" />
                <Text style={styles.primaryLabel}>Ambil foto</Text>
              </Pressable>

              {/*
                The gallery stays one tap away: a simulator, a desktop build, or a
                phone with a refused camera permission has no other way to supply
                the photograph.
              */}
              <Pressable
                style={styles.secondary}
                onPress={onPickFromLibrary}
                accessibilityRole="button"
                accessibilityLabel="Pilih dari galeri"
              >
                <Text style={styles.secondaryLabel}>Pilih dari galeri</Text>
              </Pressable>
            </>
          )}

          {cameraError ? <Text style={styles.error}>{cameraError}</Text> : null}
        </>
      ) : (
        <>
          <Text style={styles.footerHint}>Review takes 1-2 business days.</Text>

          <Pressable
            style={[styles.primary, !canSubmit && styles.primaryDisabled]}
            disabled={!canSubmit}
            onPress={onSubmit}
            accessibilityRole="button"
            accessibilityLabel="Kirim untuk ditinjau"
          >
            {submitting ? (
              <ActivityIndicator color="#ffffff" />
            ) : (
              <Text
                style={[
                  styles.primaryLabel,
                  !canSubmit && styles.primaryLabelDisabled,
                ]}
              >
                Kirim untuk ditinjau
              </Text>
            )}
          </Pressable>

          {submitError ? <Text style={styles.error}>{submitError}</Text> : null}
        </>
      )}
    </View>
  );
}
