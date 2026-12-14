import { DecidedView } from "@/components/verification/decided-view";
import { DetailsStep } from "@/components/verification/details-step";
import { CardFrame, IntroView } from "@/components/verification/intro-view";
import { SettledView } from "@/components/verification/settled-view";
import {
  backClass,
  centeredClass,
  containerClass,
  errorBoxClass,
  errorClass,
  errorTitleClass,
  flexClass,
  headerClass,
  headerTitleClass,
  hintBodyClass,
  hintClass,
  hintTitleClass,
  progressClass,
  segmentActiveClass,
  segmentClass,
  stepLabelClass,
  titlesClass,
  cameraClass,
} from "@/components/verification/styles";
import { WizardFooter } from "@/components/verification/wizard-footer";
import { Box } from "@/components/ui/box";
import { Button } from "@/components/ui/button";
import { Heading } from "@/components/ui/heading";
import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { useSubmitVerification, useVerification } from "@/lib/queries";
import {
  MAX_LEGAL_NAME,
  MIN_LEGAL_NAME,
  NIK_LENGTH,
  toIsoDate,
} from "@/lib/verification";
import { Ionicons } from "@expo/vector-icons";
import * as ImagePicker from "expo-image-picker";
import { router } from "expo-router";
import { useState } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
} from "react-native";
import { SafeAreaView, useSafeAreaInsets } from "react-native-safe-area-context";

/** The two steps the design draws: photograph the card, then confirm its details. */
type Step = 1 | 2;

/**
 * Identity verification, in the two steps the design draws.
 *
 * Step 1 photographs the card, step 2 confirms the details printed on it. The
 * photo is held in component state rather than passed through router params: a
 * file URI is not a value to put in a URL, and a reload mid-flow should return the
 * user to the start rather than to a step whose photograph is gone.
 *
 * The decision is never made here. `verification_status` is written only by the
 * review endpoints. A submission that is pending or approved replaces the wizard
 * with what the server said, because a form there would answer 409; a submission
 * that was rejected or expired replaces it too, but with the reviewer's reason and
 * a way to start again — the backend accepts a new attempt in both of those cases,
 * so hiding the form would strand the user.
 *
 * This file is the coordinator: it owns the state and the mutations, and the
 * drawing lives in `src/components/verification/`, one component per state.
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
   * `pending` and `approved` replace the wizard entirely: there is nothing to send
   * while a review is open, and nothing to send once it passed.
   */
  const settled =
    submission?.status === "pending" || submission?.status === "approved";

  /**
   * A submission that was decided against the caller — rejected, or expired
   * before anyone looked at it.
   *
   * The backend allows another attempt in both cases (it refuses only an approved
   * account or an already-pending row), so this state is not a dead end: it shows
   * what the reviewer said, and offers the wizard again.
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
   * the gallery become the same value: the upload path must not care which it got.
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
    // No cropping: the reviewer compares the whole card, and a crop that cuts the
    // NIK off is a submission that cannot be judged.
    allowsEditing: false,
    // 0.9 keeps the number legible while staying under the 5 MB ceiling. The
    // server re-encodes again to strip EXIF, which is where a KTP photograph would
    // otherwise carry the holder's coordinates.
    quality: 0.9,
  };

  /**
   * Photograph the card.
   *
   * The camera rather than the gallery, because a KTP has to be the physical card:
   * a screenshot or a forwarded image passes every gallery check and is still not
   * what a reviewer can accept. The gallery stays one tap away for a phone whose
   * camera is unavailable, and for a simulator or a desktop build where there is no
   * camera at all.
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
   * with the same image and an enabled submit button, so the most common rejection
   * ("the photo is unreadable") would be answered by sending the same photo back. A
   * new attempt starts at step 1 with nothing staged.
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
    <SafeAreaView className={containerClass} edges={["top"]}>
      <KeyboardAvoidingView
        className={flexClass}
        behavior={Platform.OS === "ios" ? "padding" : "height"}
      >
        <HStack className={headerClass}>
          <Pressable
            className={backClass}
            onPress={goBack}
            hitSlop={8}
            accessibilityRole="button"
            accessibilityLabel={step === 2 ? "Back to the photo step" : "Go back"}
          >
            <Ionicons name="arrow-back" size={18} color={colors.background} />
          </Pressable>

          {/*
            The header carries a step counter only while the wizard is running. A
            decision notice and a settled submission draw their own heading, so
            repeating "Identity Verification" up here would print it twice.
          */}
          {showWizard ? (
            started ? (
              <VStack className={titlesClass}>
                <Text size="xs" className={stepLabelClass}>
                  Step {step} of 2
                </Text>
                {/*
                  One segment per step, filled up to the current one. The design
                  draws both segments filled on step 1, which reads as "finished"
                  while the label says otherwise.
                */}
                <HStack className={progressClass}>
                  {[1, 2].map((index) => (
                    <Box
                      key={index}
                      className={
                        index <= step
                          ? `${segmentClass} ${segmentActiveClass}`
                          : segmentClass
                      }
                    />
                  ))}
                </HStack>
              </VStack>
            ) : (
              /*
                The intro is step zero: no counter and no segments, because a
                "Step 0 of 2" bar would be a fourth timeline that says nothing.
              */
              <Heading size="lg" className={headerTitleClass}>
                Identity Verification
              </Heading>
            )
          ) : null}
        </HStack>

        {isPending ? (
          <VStack className={centeredClass}>
            <ActivityIndicator color={colors.primary} />
          </VStack>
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
          <VStack className={centeredClass}>
            <VStack className={errorBoxClass}>
              <Ionicons
                name="cloud-offline-outline"
                size={30}
                color={colors.textSecondary}
              />
              <Heading size="md" className={errorTitleClass}>
                We could not load your verification status
              </Heading>
              <Text size="sm" className={errorClass}>
                {describeError(error)}
              </Text>

              <Button
                text={isRefetching ? undefined : "Coba lagi"}
                onPress={() => void refetch()}
                disabled={isRefetching}
                accessibilityRole="button"
                accessibilityLabel="Coba lagi"
                icon={
                  isRefetching ? (
                    <ActivityIndicator color="white" />
                  ) : undefined
                }
              />
            </VStack>
          </VStack>
        ) : null}

        {settled && !error && submission ? (
          <SettledView submission={submission} />
        ) : null}

        {showDecided && !error && submission ? (
          <DecidedView submission={submission} onRestart={startNewAttempt} />
        ) : null}

        {showWizard && !started && !isPending && !error ? (
          <IntroView retentionYears={submission?.retention.retention_years} />
        ) : null}

        {showWizard && !isPending && !error && started && step === 1 ? (
          <VStack className={cameraClass}>
            <CardFrame
              uri={document?.uri}
              onPress={() => void captureDocument()}
            />

            <VStack className={hintClass}>
              <Text size="sm" className={hintTitleClass}>
                Place your e-KTP inside the frame
              </Text>
              <Text size="sm" className={hintBodyClass}>
                Use the physical card. Make sure all four corners and the NIK are
                readable.
              </Text>
            </VStack>
          </VStack>
        ) : null}

        {showWizard && !isPending && !error && started && step === 2 ? (
          <DetailsStep
            uri={document?.uri}
            legalName={legalName}
            idNumber={idNumber}
            birthDate={birthDate}
            nameError={nameError}
            numberError={numberError}
            birthDateError={birthDateError}
            onLegalNameChange={setLegalName}
            onIdNumberChange={setIdNumber}
            onBirthDateChange={setBirthDate}
          />
        ) : null}

        {showWizard && !isPending && !error ? (
          <WizardFooter
            started={started}
            step={step}
            hasDocument={document !== undefined}
            canSubmit={canSubmit}
            submitting={submit.isPending}
            cameraError={cameraError}
            submitError={submit.error ? describeError(submit.error) : null}
            bottomInset={insets.bottom}
            onStart={() => setStarted(true)}
            onCapture={() => void captureDocument()}
            onPickFromLibrary={() => void pickFromLibrary()}
            onContinue={() => setStep(2)}
            onSubmit={handleSubmit}
          />
        ) : null}
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}
