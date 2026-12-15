import { SubmitError } from "@/components/feedback";
import { AppHeader, Screen, SurfaceCard } from "@/components/layout";
import { Button, type ButtonStatus } from "@/components/ui/button";
import { Heading } from "@/components/ui/heading";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { MaxContentWidth } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { useSession } from "@/lib/session-provider";
import { router, useLocalSearchParams } from "expo-router";
import { type ComponentRef, useEffect, useRef, useState } from "react";
import { TextInput, View } from "react-native";

type TextInputHandle = ComponentRef<typeof TextInput>;

const OTP_LENGTH = 6;
const RESEND_COOLDOWN_SECONDS = 60;

/**
 * Confirm the email address with the six-digit code sent at registration.
 *
 * A valid code answers with the same `{user, tokens}` shape as login, so
 * `verifyOtp` stores the session and `AuthGate` moves to `/(tabs)`; this screen
 * never navigates on success itself.
 */
export default function VerifyOtp() {
  const params = useLocalSearchParams<{ email?: string }>();
  const email = typeof params.email === "string" ? params.email : "";

  const { verifyOtp, resendOtp } = useSession();
  const [digits, setDigits] = useState<string[]>(() =>
    Array<string>(OTP_LENGTH).fill(""),
  );
  const [focusedIndex, setFocusedIndex] = useState(0);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [buttonStatus, setButtonStatus] = useState<ButtonStatus>("idle");
  const [cooldown, setCooldown] = useState(RESEND_COOLDOWN_SECONDS);
  const [resending, setResending] = useState(false);
  const inputs = useRef<(TextInputHandle | null)[]>([]);

  const code = digits.join("");

  useEffect(() => {
    if (cooldown <= 0) {
      return;
    }
    const timer = setTimeout(() => setCooldown((value) => value - 1), 1000);
    return () => clearTimeout(timer);
  }, [cooldown]);

  const focusInput = (index: number) => {
    inputs.current[index]?.focus();
  };

  const handleChange = (index: number, raw: string) => {
    const clean = raw.replace(/\D/g, "");
    setSubmitError(null);
    setInfo(null);

    if (clean.length === 0) {
      setDigits((current) => {
        const next = [...current];
        next[index] = "";
        return next;
      });
      return;
    }

    // A full paste (or fast typing) can arrive in one box: distribute it from
    // the first box when six or more digits arrive, otherwise from this box.
    if (clean.length > 1) {
      const start = clean.length >= OTP_LENGTH ? 0 : index;
      const filled = clean.slice(0, OTP_LENGTH - start);
      setDigits((current) => {
        const next = [...current];
        for (let offset = 0; offset < filled.length; offset += 1) {
          next[start + offset] = filled[offset];
        }
        return next;
      });
      focusInput(Math.min(OTP_LENGTH - 1, start + filled.length - 1));
      return;
    }

    setDigits((current) => {
      const next = [...current];
      next[index] = clean;
      return next;
    });
    if (index < OTP_LENGTH - 1) {
      focusInput(index + 1);
    }
  };

  const handleKeyPress = (index: number, key: string) => {
    if (key !== "Backspace") {
      return;
    }
    if (digits[index]) {
      setDigits((current) => {
        const next = [...current];
        next[index] = "";
        return next;
      });
      return;
    }
    if (index > 0) {
      setDigits((current) => {
        const next = [...current];
        next[index - 1] = "";
        return next;
      });
      focusInput(index - 1);
    }
  };

  const onSubmit = async () => {
    if (!email) {
      setSubmitError("Email tidak ditemukan. Silakan masuk atau daftar lagi.");
      return;
    }
    if (code.length !== OTP_LENGTH) {
      setSubmitError("Masukkan 6 digit kode OTP.");
      return;
    }
    setSubmitError(null);
    setInfo(null);
    setButtonStatus("loading");
    try {
      await verifyOtp(email, code);
      // AuthGate redirects once the session flips to signedIn.
      setButtonStatus("success");
    } catch (error) {
      setButtonStatus("idle");
      setSubmitError(describeError(error));
    }
  };

  const onResend = async () => {
    if (!email || cooldown > 0 || resending) {
      return;
    }
    setResending(true);
    setSubmitError(null);
    setInfo(null);
    try {
      await resendOtp(email);
      setCooldown(RESEND_COOLDOWN_SECONDS);
      setDigits(Array<string>(OTP_LENGTH).fill(""));
      setInfo("Kode baru sudah dikirim ke email kamu.");
      focusInput(0);
    } catch (error) {
      setSubmitError(describeError(error));
    } finally {
      setResending(false);
    }
  };

  const goBack = () => {
    if (router.canGoBack()) {
      router.back();
      return;
    }
    router.replace("/login");
  };

  /**
   * Mistyped email recovery: leave the code screen for the registration form
   * so the address, username and phone can be corrected in one place. A
   * re-registration on the same address is accepted by the backend (E-01
   * revives an unverified signup), so the corrected form is the whole flow.
   */
  const changeEmail = () => {
    router.replace("/register");
  };

  const canSubmit = code.length === OTP_LENGTH && buttonStatus === "idle";

  return (
    <Screen
      edges={["top", "bottom"]}
      keyboardAvoiding
      dismissKeyboardOnTap
      header={<AppHeader title="Verify Email" onBack={goBack} />}
    >
      <View
        className="w-full grow self-center gap-5"
        style={{ maxWidth: MaxContentWidth }}
      >
        <VStack className="gap-1">
          <Heading size="3xl" bold className="tracking-tight text-foreground">
            Verify your email
          </Heading>
          <Text size="sm" className="leading-snug text-muted-foreground">
            Kami telah mengirim kode 6 digit ke {email || "email kamu"}. Masukkan
            kode tersebut untuk mengaktifkan akunmu.
          </Text>
        </VStack>

        <SurfaceCard>
          <View className="flex-row justify-between gap-2">
            {digits.map((digit, index) => (
              <TextInput
                key={index}
                ref={(instance) => {
                  inputs.current[index] = instance;
                }}
                // `min-w-0` and a zero basis: on web a text input has an
                // intrinsic width that would otherwise push six boxes past the
                // card edge instead of sharing the row evenly.
                style={{ flex: 1, minWidth: 0 }}
                className={`h-14 flex-1 rounded-xl border text-center text-xl font-bold text-foreground ${
                  focusedIndex === index
                    ? "border-primary bg-accent"
                    : "border-border bg-secondary"
                }`}
                value={digit}
                onChangeText={(text) => handleChange(index, text)}
                onKeyPress={(event) =>
                  handleKeyPress(index, event.nativeEvent.key)
                }
                onFocus={() => setFocusedIndex(index)}
                autoFocus={index === 0}
                keyboardType="number-pad"
                inputMode="numeric"
                autoComplete="one-time-code"
                textContentType="oneTimeCode"
                maxLength={OTP_LENGTH}
                selectTextOnFocus
                accessibilityLabel={`Digit ${index + 1}`}
              />
            ))}
          </View>

          {info ? (
            <Text size="xs" className="text-success">
              {info}
            </Text>
          ) : null}

          {submitError ? <SubmitError message={submitError} /> : null}

          <Button
            text="Verify Email"
            status={buttonStatus}
            disabled={!canSubmit}
            onPress={() => void onSubmit()}
          />

          <Pressable
            onPress={() => void onResend()}
            disabled={cooldown > 0 || resending}
            className="items-center py-1"
            accessibilityRole="button"
            accessibilityLabel="Resend verification code"
            accessibilityState={{ disabled: cooldown > 0 || resending }}
          >
            <Text
              size="xs"
              className={
                cooldown > 0 || resending
                  ? "text-center text-tertiary-foreground"
                  : "text-center font-semibold text-primary"
              }
            >
              {cooldown > 0
                ? `Kirim ulang kode dalam ${cooldown} dtk`
                : resending
                  ? "Mengirim…"
                  : "Resend code"}
            </Text>
          </Pressable>

          <Pressable
            onPress={changeEmail}
            className="items-center py-1"
            accessibilityRole="button"
            accessibilityLabel="Change registration details"
          >
            <Text size="xs" className="text-center text-muted-foreground">
              Salah email?{" "}
              <Text size="xs" className="font-semibold text-primary">
                Change email
              </Text>
            </Text>
          </Pressable>
        </SurfaceCard>
      </View>
    </Screen>
  );
}
