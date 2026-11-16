import { Input } from "@/components/ui/input";
import { colors, Fonts } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { useSubmitVerification, useVerification } from "@/lib/queries";
import type { VerificationView } from "@/lib/types";
import { Ionicons } from "@expo/vector-icons";
import { Image } from "expo-image";
import * as ImagePicker from "expo-image-picker";
import { router } from "expo-router";
import { useState } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { SafeAreaView, useSafeAreaInsets } from "react-native-safe-area-context";

/** The two steps the design draws: photograph the card, then confirm its details. */
type Step = 1 | 2;

const NIK_LENGTH = 16;
const MIN_LEGAL_NAME = 3;
const MAX_LEGAL_NAME = 150;
const MIN_BIRTH_YEAR = 1900;

/**
 * `DD/MM/YYYY` as it is typed, rebuilt from the digits so a slash the user types
 * lands where it belongs instead of being appended twice.
 */
function maskBirthDate(raw: string): string {
  const digits = raw.replace(/\D/g, "").slice(0, 8);
  return [digits.slice(0, 2), digits.slice(2, 4), digits.slice(4, 8)]
    .filter((part) => part.length > 0)
    .join("/");
}

/**
 * `DD/MM/YYYY` to the `YYYY-MM-DD` the API takes, or null when it is not a real
 * date. Checked by round-tripping through `Date`: 31/02/1990 has the right shape
 * and is not a day, and the server would reject it after a request.
 */
function toIsoDate(value: string): string | null {
  const match = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(value);
  if (!match) {
    return null;
  }

  const day = Number(match[1]);
  const month = Number(match[2]);
  const year = Number(match[3]);
  const date = new Date(year, month - 1, day);

  if (
    date.getFullYear() !== year ||
    date.getMonth() !== month - 1 ||
    date.getDate() !== day
  ) {
    return null;
  }
  if (year < MIN_BIRTH_YEAR || date > new Date()) {
    return null;
  }

  return `${match[3]}-${match[2]}-${match[1]}`;
}

/** What a settled submission reads as. */
function statusLabel(view: VerificationView): string {
  switch (view.status) {
    case "pending":
      return "Pending review";
    case "approved":
      return "Verified";
    case "rejected":
      return "Rejected";
    case "expired":
      return "Expired";
  }
}

/**
 * Identity verification, in the two steps the design draws.
 *
 * Step 1 photographs the card, step 2 confirms the details printed on it. The
 * photo is held in component state rather than passed through router params: a
 * file URI is not a value to put in a URL, and a reload mid-flow should return
 * the user to the start rather than to a step whose photograph is gone.
 *
 * The decision is never made here. `verification_status` is written only by the
 * review endpoints. A submission that is pending or approved replaces the wizard
 * with what the server said, because a form there would answer 409; a submission
 * that was rejected or expired replaces it too, but with the reviewer's reason
 * and a way to start again — the backend accepts a new attempt in both of those
 * cases, so hiding the form would strand the user.
 */
export default function VerificationScreen() {
  const {
    data: submission,
    isPending,
    error,
    refetch,
    isRefetching,
  } = useVerification();
  const submit = useSubmitVerification();
  const insets = useSafeAreaInsets();

  const [started, setStarted] = useState(false);
  const [step, setStep] = useState<Step>(1);
  const [document, setDocument] = useState<
    { uri: string; name: string; type: string; file?: File } | undefined
  >();
  const [legalName, setLegalName] = useState("");
  const [idNumber, setIdNumber] = useState("");
  const [birthDate, setBirthDate] = useState("");

  const trimmedName = legalName.trim();
  const isoBirthDate = toIsoDate(birthDate);

  const nameError =
    trimmedName.length > 0 && trimmedName.length < MIN_LEGAL_NAME
      ? "Nama minimal 3 karakter."
      : trimmedName.length > MAX_LEGAL_NAME
        ? "Nama maksimal 150 karakter."
        : undefined;

  const numberError =
    idNumber.length > 0 && idNumber.length !== NIK_LENGTH
      ? "NIK harus 16 digit."
      : undefined;

  const birthDateError =
    birthDate.length === 10 && isoBirthDate === null
      ? "Tanggal lahir tidak valid."
      : undefined;

  const canSubmit =
    trimmedName.length >= MIN_LEGAL_NAME &&
    trimmedName.length <= MAX_LEGAL_NAME &&
    idNumber.length === NIK_LENGTH &&
    isoBirthDate !== null &&
    document !== undefined &&
    !submit.isPending;

  /**
   * A submission the reviewer has answered, one way or the other.
   *
   * `pending` and `approved` replace the wizard entirely: there is nothing to
   * send while a review is open, and nothing to send once it passed.
   */
  const settled =
    submission?.status === "pending" || submission?.status === "approved";

  /**
   * A submission that was decided against the caller — rejected, or expired
   * before anyone looked at it.
   *
   * The backend allows another attempt in both cases (it refuses only an
   * approved account or an already-pending row), so this state is not a dead end:
   * it shows what the reviewer said, and offers the wizard again.
   */
  const decided =
    submission?.status === "rejected" || submission?.status === "expired";

  // Which submission the user chose to start a new attempt from, by id.
  //
  // Keyed on the id rather than a boolean so it cannot outlive the decision it
  // belongs to: once a *different* submission arrives — a resubmission that was
  // refused again, or a decision made while this screen stayed mounted — the ids
  // no longer match, the notice comes back, and the reviewer's reason is shown
  // before the next attempt instead of being skipped.
  const [attemptFrom, setAttemptFrom] = useState<string | null>(null);
  const showDecided = decided && submission?.id !== attemptFrom;
  const showWizard = !settled && !showDecided;

  const [cameraError, setCameraError] = useState<string | null>(null);

  /**
   * Keep the picked asset.
   *
   * Shared by both sources so a photo taken with the camera and one chosen from
   * the gallery become the same value: the upload path must not care which it
   * got.
   */
  const acceptAsset = (result: ImagePicker.ImagePickerResult) => {
    if (result.canceled) {
      return;
    }
    const asset = result.assets[0];
    setDocument({
      uri: asset.uri,
      name: asset.fileName ?? `ktp.${asset.mimeType?.split("/")[1] ?? "jpg"}`,
      type: asset.mimeType ?? "image/jpeg",
      file: asset.file,
    });
    setCameraError(null);
  };

  const options: ImagePicker.ImagePickerOptions = {
    mediaTypes: ["images"],
    // No cropping: the reviewer compares the whole card, and a crop that cuts
    // the NIK off is a submission that cannot be judged.
    allowsEditing: false,
    // 0.9 keeps the number legible while staying under the 5 MB ceiling. The
    // server re-encodes again to strip EXIF, which is where a KTP photograph
    // would otherwise carry the holder's coordinates.
    quality: 0.9,
  };

  /**
   * Photograph the card.
   *
   * The camera rather than the gallery, because a KTP has to be the physical
   * card: a screenshot or a forwarded image passes every gallery check and is
   * still not what a reviewer can accept. The gallery stays one tap away for a
   * phone whose camera is unavailable, and for a simulator or a desktop build
   * where there is no camera at all.
   */
  const captureDocument = async () => {
    const permission = await ImagePicker.requestCameraPermissionsAsync();
    if (!permission.granted) {
      setCameraError(
        "Izin kamera ditolak. Pilih foto dari galeri, atau aktifkan izin kamera di pengaturan.",
      );
      return;
    }
    acceptAsset(await ImagePicker.launchCameraAsync(options));
  };

  const pickFromLibrary = async () => {
    acceptAsset(await ImagePicker.launchImageLibraryAsync(options));
  };

  const handleSubmit = () => {
    if (!canSubmit || !document || !isoBirthDate) {
      return;
    }
    submit.mutate({
      legal_name: trimmedName,
      id_number: idNumber,
      birth_date: isoBirthDate,
      document,
    });
  };

  /**
   * Begin a new attempt after a refusal.
   *
   * Every field of the wizard is reset, not just the flag that hides the notice.
   * The screen is at step 2 with the refused photograph still staged when this is
   * pressed — carrying that state over would drop the user onto the details step
   * with the same image and an enabled submit button, so the most common
   * rejection ("the photo is unreadable") would be answered by sending the same
   * photo back. A new attempt starts at step 1 with nothing staged.
   *
   * The mutation is reset too: its error belongs to the attempt that just ended,
   * and showing it over an untouched form would read as a failure of the new one.
   */
  const startNewAttempt = () => {
    if (submission) {
      setAttemptFrom(submission.id);
    }
    setStarted(false);
    setStep(1);
    setDocument(undefined);
    setLegalName("");
    setIdNumber("");
    setBirthDate("");
    setCameraError(null);
    submit.reset();
  };

  const goBack = () => {
    // Only the wizard has earlier steps to rewind to; a decision notice and a
    // settled submission do not, so the button leaves the screen instead of
    // rewinding a step that is no longer rendered.
    if (showWizard && started) {
      if (step === 2) {
        setStep(1);
      } else {
        setStarted(false);
      }
      return;
    }
    // A deep link into this screen has nothing behind it, so the profile is the
    // honest destination rather than a `back()` that does nothing.
    if (router.canGoBack()) {
      router.back();
    } else {
      router.replace("/profile");
    }
  };

  return (
    <SafeAreaView style={styles.container} edges={["top"]}>
      <KeyboardAvoidingView
        style={styles.flex}
        behavior={Platform.OS === "ios" ? "padding" : undefined}
      >
        <View style={styles.header}>
          <Pressable
            style={styles.back}
            onPress={goBack}
            hitSlop={8}
            accessibilityRole="button"
            accessibilityLabel={step === 2 ? "Back to the photo step" : "Go back"}
          >
            <Ionicons name="arrow-back" size={18} color="#ffffff" />
          </Pressable>

          {/*
            The header carries a step counter only while the wizard is running.
            A decision notice and a settled submission draw their own heading, so
            repeating "Identity Verification" up here would print it twice.
          */}
          {showWizard ? (
            started ? (
              <View style={styles.titles}>
                <Text style={styles.stepLabel}>Step {step} of 2</Text>
                {/*
                  One segment per step, filled up to the current one. The design
                  draws both segments filled on step 1, which reads as "finished"
                  while the label says otherwise.
                */}
                <View style={styles.progress}>
                  {[1, 2].map((index) => (
                    <View
                      key={index}
                      style={[
                        styles.segment,
                        index <= step ? styles.segmentActive : null,
                      ]}
                    />
                  ))}
                </View>
              </View>
            ) : (
              /*
                The intro is step zero: no counter and no segments, because a
                "Step 0 of 2" bar would be a fourth timeline that says nothing.
              */
              <Text style={styles.headerTitle}>Identity Verification</Text>
            )
          ) : null}
        </View>

        {isPending ? (
          <View style={styles.centered}>
            <ActivityIndicator color={colors.primary} />
          </View>
        ) : null}

        {/*
          A failed read is its own state: the spinner above is "not yet", the
          wizard below is "nothing submitted", and neither is true here. It also
          suppresses the settled and decision views even when cached data is still
          in hand — a refetch that failed leaves the old status on screen, and a
          confident "Pending review" that the server never confirmed is the exact
          thing this screen must not do.
        */}
        {error && !isPending ? (
          <View style={styles.centered}>
            <View style={styles.errorBox}>
              <Ionicons name="cloud-offline-outline" size={30} color={MUTED} />
              <Text style={styles.errorTitle}>
                We could not load your verification status
              </Text>
              <Text style={styles.error}>{describeError(error)}</Text>

              <Pressable
                style={[styles.primary, styles.errorRetry]}
                onPress={() => void refetch()}
                disabled={isRefetching}
                accessibilityRole="button"
                accessibilityLabel="Coba lagi"
              >
                {isRefetching ? (
                  <ActivityIndicator color="#ffffff" />
                ) : (
                  <Text style={styles.primaryLabel}>Coba lagi</Text>
                )}
              </Pressable>
            </View>
          </View>
        ) : null}

        {settled && !error && submission ? (
          <SettledView submission={submission} />
        ) : null}

        {showDecided && !error && submission ? (
          <DecidedView submission={submission} onRestart={startNewAttempt} />
        ) : null}

        {showWizard && !started && !isPending && !error ? (
          <ScrollView
            style={styles.flex}
            contentContainerStyle={styles.introContent}
            showsVerticalScrollIndicator={false}
          >
            <View style={styles.hero}>
              <View style={styles.heroIcon}>
                <Ionicons name="shield-checkmark" size={32} color={BLUE} />
              </View>
              <View style={styles.heroText}>
                <Text style={styles.heroHeading}>Verify your identity</Text>
                <Text style={styles.heroBody}>
                  Complete verification to unlock full access to quests. Most
                  checks finish in 1-2 business days.
                </Text>
              </View>
            </View>

            <View style={styles.steps}>
              {(
                [
                  [
                    1,
                    "Foto e-KTP",
                    "Use your original card. All four corners visible, no glare, not expired.",
                  ],
                  [
                    2,
                    "Lengkapi data diri",
                    "Full name, NIK and birth date exactly as printed on the card.",
                  ],
                ] as const
              ).map(([number, title, body]) => (
                <View key={number} style={styles.stepRow}>
                  <View style={styles.stepNumber}>
                    <Text style={styles.stepNumberText}>{number}</Text>
                  </View>
                  <View style={styles.stepText}>
                    <Text style={styles.stepTitle}>{title}</Text>
                    <Text style={styles.stepBody}>{body}</Text>
                  </View>
                </View>
              ))}
            </View>

            <View style={styles.privacy}>
              <Text style={styles.privacyHeading}>
                Your data stays confidential
              </Text>
              <Text style={styles.privacyBody}>
                {submission
                  ? `Used only for verification, in accordance with legal regulations. Deleted ${submission.retention.retention_years} years after a decision.`
                  : "Used only for verification, in accordance with legal regulations."}
              </Text>
            </View>
          </ScrollView>
        ) : null}

        {showWizard && !isPending && !error && started && step === 1 ? (
          <View style={styles.camera}>
            <Pressable
              style={styles.cardFrame}
              onPress={() => void captureDocument()}
              accessibilityRole="button"
              accessibilityLabel="Take an e-KTP photo"
            >
              {document ? (
                <Image
                  source={{ uri: document.uri }}
                  style={styles.cardPreview}
                  contentFit="cover"
                />
              ) : null}
              <Corner style={styles.cornerTL} />
              <Corner style={styles.cornerTR} />
              <Corner style={styles.cornerBR} />
              <Corner style={styles.cornerBL} />
            </Pressable>

            <View style={styles.hint}>
              <Text style={styles.hintTitle}>
                Place your e-KTP inside the frame
              </Text>
              <Text style={styles.hintBody}>
                Use the physical card. Make sure all four corners and the NIK are
                readable.
              </Text>
            </View>
          </View>
        ) : null}

        {showWizard && !isPending && !error && started && step === 2 ? (
          <ScrollView
            style={styles.flex}
            contentContainerStyle={styles.content}
            showsVerticalScrollIndicator={false}
            keyboardShouldPersistTaps="handled"
          >
            <View style={styles.intro}>
              <Text style={styles.heading}>Confirm your details</Text>
              <Text style={styles.description}>
                Type them exactly as printed on the e-KTP you just photographed.
              </Text>
            </View>

            {/*
              The photograph taken in step 1, so the details are typed against the
              card they came from instead of from memory.
            */}
            {document ? (
              <Image
                source={{ uri: document.uri }}
                style={styles.preview}
                contentFit="contain"
              />
            ) : null}

            <View style={styles.fields}>
              <Input
                label="Full name on the e-KTP"
                placeholder="Nama lengkap sesuai KTP"
                autoCapitalize="words"
                value={legalName}
                onChangeText={setLegalName}
                error={nameError}
              />
              <Input
                label="Nomor e-KTP"
                placeholder="16 digit"
                keyboardType="number-pad"
                inputMode="numeric"
                maxLength={NIK_LENGTH}
                value={idNumber}
                onChangeText={(text) =>
                  setIdNumber(text.replace(/\D/g, "").slice(0, NIK_LENGTH))
                }
                error={numberError}
              />
              <Input
                label="Tanggal Lahir"
                placeholder="DD / MM / YYYY"
                keyboardType="number-pad"
                inputMode="numeric"
                maxLength={10}
                value={birthDate}
                onChangeText={(text) => setBirthDate(maskBirthDate(text))}
                error={birthDateError}
              />
            </View>
          </ScrollView>
        ) : null}

        {showWizard && !isPending && !error ? (
          <View
            style={[styles.footer, { paddingBottom: Math.max(insets.bottom, 20) }]}
          >
            {!started ? (
              <>
                <Text style={styles.footerHint}>
                  Have your e-KTP ready before you start.
                </Text>

                <Pressable
                  style={styles.primary}
                  onPress={() => setStarted(true)}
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
                      <Ionicons
                        name="checkmark-circle"
                        size={12}
                        color="#5ad18b"
                      />
                      <Text style={styles.chipLabel}>{tip}</Text>
                    </View>
                  ))}
                </View>

                {/*
                  One primary action at a time. Before a photograph the camera is
                  the primary and the gallery the fallback; after one, continuing
                  is primary and retaking is the fallback. Stacking three
                  full-width buttons would make the next step look optional.
                */}
                {document ? (
                  <>
                    <Pressable
                      style={styles.primary}
                      onPress={() => setStep(2)}
                      accessibilityRole="button"
                      accessibilityLabel="Continue to details"
                    >
                      <Text style={styles.primaryLabel}>Lanjutkan</Text>
                      <Ionicons name="arrow-forward" size={16} color="#ffffff" />
                    </Pressable>

                    <Pressable
                      style={styles.secondary}
                      onPress={() => void captureDocument()}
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
                      onPress={() => void captureDocument()}
                      accessibilityRole="button"
                      accessibilityLabel="Ambil foto"
                    >
                      <Ionicons name="camera" size={20} color="#ffffff" />
                      <Text style={styles.primaryLabel}>Ambil foto</Text>
                    </Pressable>

                    {/*
                      The gallery stays one tap away: a simulator, a desktop
                      build, or a phone with a refused camera permission has no
                      other way to supply the photograph.
                    */}
                    <Pressable
                      style={styles.secondary}
                      onPress={() => void pickFromLibrary()}
                      accessibilityRole="button"
                      accessibilityLabel="Pilih dari galeri"
                    >
                      <Text style={styles.secondaryLabel}>Pilih dari galeri</Text>
                    </Pressable>
                  </>
                )}

                {cameraError ? (
                  <Text style={styles.error}>{cameraError}</Text>
                ) : null}
              </>
            ) : (
              <>
                <Text style={styles.footerHint}>
                  Review takes 1-2 business days.
                </Text>

                <Pressable
                  style={[styles.primary, !canSubmit && styles.primaryDisabled]}
                  disabled={!canSubmit}
                  onPress={handleSubmit}
                  accessibilityRole="button"
                  accessibilityLabel="Kirim untuk ditinjau"
                >
                  {submit.isPending ? (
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

                {submit.error ? (
                  <Text style={styles.error}>{describeError(submit.error)}</Text>
                ) : null}
              </>
            )}
          </View>
        ) : null}
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

/** One corner bracket of the card frame, drawn with two strokes rather than an icon. */
function Corner({ style }: { style: object }) {
  return (
    <View style={[styles.corner, style]}>
      <View style={styles.cornerHorizontal} />
      <View style={styles.cornerVertical} />
    </View>
  );
}

/**
 * A submission that can no longer be edited.
 *
 * Rendered instead of the wizard because the endpoint answers 409 for a pending
 * or approved row: a form that always fails teaches the user nothing.
 */
function SettledView({ submission }: { submission: VerificationView }) {
  return (
    <ScrollView
      style={styles.flex}
      contentContainerStyle={styles.content}
      showsVerticalScrollIndicator={false}
    >
      <View style={styles.intro}>
        <Text style={styles.heading}>Identity verification</Text>
        <Text style={styles.description}>
          {submission.status === "approved"
            ? "Your identity is verified. You can publish and apply to quests."
            : "An administrator is reviewing your e-KTP. This usually takes 1-2 business days."}
        </Text>
      </View>

      <View style={styles.statusCard}>
        <View style={styles.statusRow}>
          <Text style={styles.statusTitle}>Basic verification</Text>
          <View style={styles.statusPill}>
            <Text style={styles.statusPillText}>{statusLabel(submission)}</Text>
          </View>
        </View>

        <View style={styles.divider} />

        <RecordRow label="Name on document" value={submission.legal_name} />
        <RecordRow label="Nomor e-KTP" value={submission.id_number} />
        <RecordRow
          label="Tanggal Lahir"
          value={submission.birth_date ?? "—"}
        />
        <RecordRow label="Submitted" value={formatDate(submission.submitted_at)} />
        {submission.reviewed_at ? (
          <RecordRow label="Reviewed" value={formatDate(submission.reviewed_at)} />
        ) : null}
      </View>

      <View style={styles.privacy}>
        <Text style={styles.privacyHeading}>Your data stays confidential</Text>
        <Text style={styles.privacyBody}>
          {`Used only for verification, in accordance with legal regulations. Deleted ${submission.retention.retention_years} years after a decision.`}
        </Text>
      </View>
    </ScrollView>
  );
}

/**
 * A submission that was refused, or one that expired before anyone read it.
 *
 * Shown instead of the wizard until the user chooses to try again, because the
 * reason is the whole point of the screen: a user who cannot see why their e-KTP
 * was rejected sends the same photograph back. The backend accepts a new attempt
 * after either outcome — it refuses only an approved account or an already
 * pending row — so the notice ends in that action rather than in a dead end.
 */
function DecidedView({
  submission,
  onRestart,
}: {
  submission: VerificationView;
  onRestart: () => void;
}) {
  const rejected = submission.status === "rejected";

  return (
    <ScrollView
      style={styles.flex}
      contentContainerStyle={styles.content}
      showsVerticalScrollIndicator={false}
    >
      <View style={styles.intro}>
        <Text style={styles.heading}>Identity verification</Text>
        <Text style={styles.description}>
          {rejected
            ? "Your last submission was not accepted. You can send a new one."
            : "Your last submission expired before an administrator reviewed it. You can send a new one."}
        </Text>
      </View>

      <View style={styles.statusCard}>
        <View style={styles.statusRow}>
          <Text style={styles.statusTitle}>Basic verification</Text>
          <View style={styles.statusPill}>
            <Text style={styles.statusPillText}>{statusLabel(submission)}</Text>
          </View>
        </View>

        <View style={styles.divider} />

        {/*
          The reviewer's own words, unedited. It is the only explanation the user
          gets, and a reworded version is one they cannot quote back when they ask
          about the decision.
        */}
        {submission.rejection_reason ? (
          <Text style={styles.rejection}>{submission.rejection_reason}</Text>
        ) : null}

        <RecordRow label="Name on document" value={submission.legal_name} />
        <RecordRow label="Nomor e-KTP" value={submission.id_number} />
        <RecordRow label="Submitted" value={formatDate(submission.submitted_at)} />
        {submission.reviewed_at ? (
          <RecordRow label="Reviewed" value={formatDate(submission.reviewed_at)} />
        ) : null}
      </View>

      <View style={styles.privacy}>
        <Text style={styles.privacyHeading}>Your data stays confidential</Text>
        <Text style={styles.privacyBody}>
          {`Used only for verification, in accordance with legal regulations. Deleted ${submission.retention.retention_years} years after a decision.`}
        </Text>
      </View>

      <Pressable
        style={styles.primary}
        onPress={onRestart}
        accessibilityRole="button"
        accessibilityLabel="Start a new verification"
      >
        <Text style={styles.primaryLabel}>Mulai verifikasi baru</Text>
      </Pressable>
    </ScrollView>
  );
}

function RecordRow({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.recordRow}>
      <Text style={styles.recordLabel}>{label}</Text>
      <Text style={styles.recordValue} numberOfLines={1}>
        {value}
      </Text>
    </View>
  );
}

function formatDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return date.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

const BLUE = "#056dff";
const INK = "#17202e";
const MUTED = "#596579";
const BORDER = "#e2e7ee";

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#ffffff" },
  flex: { flex: 1 },
  centered: { flex: 1, alignItems: "center", justifyContent: "center", padding: 24 },
  header: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    height: 44,
    paddingHorizontal: 20,
  },
  back: {
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: BLUE,
    alignItems: "center",
    justifyContent: "center",
  },
  titles: { flex: 1, gap: 4 },
  headerTitle: {
    flex: 1,
    fontSize: 20,
    fontWeight: "500",
    letterSpacing: -0.4,
    color: INK,
    fontFamily: Fonts?.sans,
  },
  introContent: {
    paddingHorizontal: 24,
    paddingTop: 24,
    paddingBottom: 20,
    gap: 20,
  },
  hero: { alignItems: "center", gap: 16 },
  heroIcon: {
    width: 72,
    height: 72,
    borderRadius: 999,
    backgroundColor: "#f0f6ff",
    alignItems: "center",
    justifyContent: "center",
  },
  heroText: { gap: 8, alignItems: "center" },
  heroHeading: {
    fontSize: 28,
    lineHeight: 34,
    letterSpacing: -1.12,
    color: INK,
    textAlign: "center",
    fontFamily: Fonts?.sans,
  },
  heroBody: {
    fontSize: 15,
    lineHeight: 22,
    letterSpacing: -0.6,
    color: MUTED,
    textAlign: "center",
    fontFamily: Fonts?.sans,
  },
  steps: { gap: 18 },
  stepRow: { flexDirection: "row", gap: 12 },
  stepNumber: {
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: "#f0f6ff",
    alignItems: "center",
    justifyContent: "center",
  },
  stepNumberText: {
    fontSize: 14,
    lineHeight: 20,
    color: "#0561de",
    fontFamily: Fonts?.sans,
  },
  stepText: { flex: 1, gap: 2 },
  stepTitle: {
    fontSize: 16,
    lineHeight: 24,
    letterSpacing: -0.64,
    color: INK,
    fontFamily: Fonts?.sans,
  },
  stepBody: {
    fontSize: 13,
    lineHeight: 20,
    letterSpacing: -0.52,
    color: MUTED,
    fontFamily: Fonts?.sans,
  },
  stepLabel: {
    fontSize: 12,
    lineHeight: 16,
    color: MUTED,
    fontFamily: Fonts?.sans,
  },
  progress: { flexDirection: "row", gap: 6, width: 200 },
  segment: {
    flex: 1,
    height: 4,
    borderRadius: 999,
    backgroundColor: BORDER,
  },
  segmentActive: { backgroundColor: BLUE },
  camera: {
    flex: 1,
    justifyContent: "center",
    alignItems: "center",
    gap: 20,
    paddingHorizontal: 24,
  },
  cardFrame: {
    width: "100%",
    height: 214,
    borderRadius: 16,
    borderWidth: 2,
    borderColor: BLUE,
    backgroundColor: "#f7f9fc",
    overflow: "hidden",
  },
  cardPreview: { width: "100%", height: "100%" },
  corner: { position: "absolute", width: 24, height: 24 },
  cornerHorizontal: {
    position: "absolute",
    left: 0,
    right: 0,
    top: 0,
    height: 3,
    borderRadius: 2,
    backgroundColor: BLUE,
  },
  cornerVertical: {
    position: "absolute",
    top: 0,
    bottom: 0,
    left: 0,
    width: 3,
    borderRadius: 2,
    backgroundColor: BLUE,
  },
  cornerTL: { left: 10, top: 10 },
  // The other three are the same bracket rotated, so each one hides the arm it
  // does not need instead of duplicating four different drawings.
  cornerTR: { right: 10, top: 10, transform: [{ rotate: "90deg" }] },
  cornerBR: { right: 10, bottom: 10, transform: [{ rotate: "180deg" }] },
  cornerBL: { left: 10, bottom: 10, transform: [{ rotate: "270deg" }] },
  hint: { width: 300, gap: 6, alignItems: "center" },
  hintTitle: {
    fontSize: 15,
    fontWeight: "500",
    color: INK,
    textAlign: "center",
    fontFamily: Fonts?.sans,
  },
  hintBody: {
    fontSize: 13,
    lineHeight: 20,
    color: MUTED,
    textAlign: "center",
    fontFamily: Fonts?.sans,
  },
  content: { paddingHorizontal: 24, paddingTop: 16, paddingBottom: 20, gap: 16 },
  intro: { gap: 6 },
  heading: {
    fontSize: 22,
    lineHeight: 28,
    letterSpacing: -0.88,
    color: INK,
    fontFamily: Fonts?.sans,
  },
  description: {
    fontSize: 13,
    lineHeight: 20,
    color: MUTED,
    fontFamily: Fonts?.sans,
  },
  preview: {
    width: "100%",
    height: 197,
    borderRadius: 16,
    backgroundColor: "#f7f9fc",
  },
  fields: { gap: 14 },
  footer: {
    gap: 14,
    paddingTop: 16,
    paddingHorizontal: 24,
    borderTopWidth: 1,
    borderTopColor: BORDER,
  },
  tips: { flexDirection: "row", gap: 8 },
  chip: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    paddingVertical: 6,
    paddingHorizontal: 10,
    borderRadius: 999,
    backgroundColor: "#f0f2f5",
  },
  chipLabel: { fontSize: 11, color: MUTED, fontFamily: Fonts?.sans },
  primary: {
    height: 52,
    borderRadius: 999,
    backgroundColor: BLUE,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
  },
  primaryDisabled: { backgroundColor: "#f0f2f5" },
  primaryLabel: {
    fontSize: 16,
    color: "#ffffff",
    fontFamily: Fonts?.sans,
  },
  primaryLabelDisabled: { color: MUTED },
  secondary: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    paddingVertical: 8,
  },
  secondaryLabel: {
    fontSize: 14,
    fontWeight: "500",
    color: BLUE,
    fontFamily: Fonts?.sans,
  },
  footerHint: {
    fontSize: 12,
    lineHeight: 14,
    color: MUTED,
    textAlign: "center",
    fontFamily: Fonts?.sans,
  },
  statusCard: {
    backgroundColor: "#ffffff",
    borderRadius: 16,
    borderWidth: 1,
    borderColor: BORDER,
    padding: 18,
    gap: 12,
  },
  statusRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 8,
  },
  statusTitle: {
    flexShrink: 1,
    fontSize: 16,
    lineHeight: 24,
    color: INK,
    fontFamily: Fonts?.sans,
    letterSpacing: -0.64,
  },
  statusPill: {
    backgroundColor: "#f0f2f5",
    borderRadius: 20,
    paddingVertical: 4,
    paddingHorizontal: 10,
  },
  statusPillText: {
    fontSize: 12,
    fontWeight: "500",
    color: MUTED,
    fontFamily: Fonts?.sans,
  },
  divider: { height: 1, backgroundColor: BORDER },
  recordRow: { flexDirection: "row", justifyContent: "space-between", gap: 16 },
  recordLabel: { fontSize: 13, color: MUTED, fontFamily: Fonts?.sans },
  recordValue: {
    flexShrink: 1,
    fontSize: 13,
    fontWeight: "500",
    color: INK,
    fontFamily: Fonts?.sans,
    textAlign: "right",
  },
  rejection: {
    fontSize: 13,
    lineHeight: 19,
    color: colors.error,
    fontFamily: Fonts?.sans,
  },
  privacy: {
    backgroundColor: "#f0f6ff",
    borderRadius: 12,
    padding: 16,
    gap: 6,
  },
  privacyHeading: {
    fontSize: 15,
    lineHeight: 20,
    color: INK,
    fontFamily: Fonts?.sans,
    letterSpacing: -0.6,
  },
  privacyBody: {
    fontSize: 13,
    lineHeight: 20,
    color: MUTED,
    fontFamily: Fonts?.sans,
  },
  error: {
    fontSize: 13,
    lineHeight: 19,
    color: colors.error,
    fontFamily: Fonts?.sans,
  },
  errorBox: { alignItems: "center", gap: 10, width: "100%" },
  errorTitle: {
    fontSize: 16,
    lineHeight: 22,
    textAlign: "center",
    color: INK,
    fontFamily: Fonts?.sans,
    letterSpacing: -0.4,
  },
  // Full width inside the centred column, so the pill does not shrink to its
  // label the way a flex child would.
  errorRetry: { alignSelf: "stretch", marginTop: 6 },
});
