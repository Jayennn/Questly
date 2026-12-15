import { SubmitError } from "@/components/feedback";
import { Screen, SurfaceCard } from "@/components/layout";
import { Box } from "@/components/ui/box";
import { Button, type ButtonStatus } from "@/components/ui/button";
import { Heading } from "@/components/ui/heading";
import { HStack } from "@/components/ui/hstack";
import { Input } from "@/components/ui/input";
import { StyledImage, StyledLinearGradient } from "@/components/ui/interop";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors, MaxContentWidth } from "@/constants/theme";
import { ApiError, describeError } from "@/lib/api";
import { goBackOrReplace, replaceAuthStep } from "@/lib/navigation";
import { useSession } from "@/lib/session-provider";
import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { useRef, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { View } from "react-native";

interface RegisterFormInputs {
  username: string;
  email: string;
  phone: string;
  password: string;
}

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/**
 * The stored form of an Indonesian number: `+62`, a subscriber part that cannot
 * start with 0 or 1, and 8 to 12 digits — which is what fits the 15-character
 * column alongside the plus and the country code.
 *
 * Mirrors `RegisterSerializer.validate_phone_number` exactly. A looser rule here
 * would let a number through to a server refusal, and the screen would then have
 * to explain it with the "already registered" message, which would be a lie.
 */
const E164_INDONESIAN = /^\+62[2-9]\d{7,11}$/;

/**
 * A phone number as the API stores it.
 *
 * The backend keeps E.164 (`+62…`) and stores what it is sent, while people type
 * what is printed on their SIM: `0812…`, `62812…`, or a pasted
 * `+62 812-3456-7890`. Sending the local form would register a number nothing
 * else on the platform can dial, so the form normalises before it submits.
 */
function toE164(raw: string): string {
  let digits = raw.replace(/\D/g, "");
  // `0062…` is the international prefix written the old way; without this it
  // would be stored as a country code of 00.
  if (digits.startsWith("00")) {
    digits = digits.slice(2);
  }
  if (digits.startsWith("62")) {
    return `+${digits}`;
  }
  if (digits.startsWith("0")) {
    return `+62${digits.slice(1)}`;
  }
  if (digits.startsWith("8")) {
    return `+62${digits}`;
  }
  return `+${digits}`;
}

/**
 * UTF-8 length, because bcrypt hashes at most 72 bytes of a password.
 *
 * `encodeURIComponent` leaves the unreserved ASCII characters as themselves and
 * escapes everything else as a percent-triplet, so each triplet stands for one
 * byte of the original.
 */
function utf8Length(value: string): number {
  try {
    return encodeURIComponent(value).replace(/%[0-9A-F]{2}/gi, "x").length;
  } catch {
    // `encodeURIComponent` throws on a lone surrogate, which pasted text can
    // carry. There is no valid encoding for it, so it is not a password the
    // server could store either: report a length no rule accepts.
    return Number.POSITIVE_INFINITY;
  }
}

/** The server's field names, mapped onto this form's. */
const FORM_FIELDS: Record<string, keyof RegisterFormInputs> = {
  username: "username",
  email: "email",
  phone_number: "phone",
  password: "password",
};

/**
 * What a named field means when the server refuses a registration.
 *
 * The form mirrors the server's rules for username, phone and password, so a
 * refusal on one of those fields means the value is already taken. Email is the
 * exception: the server's address validator is stricter than the pattern here,
 * so its message stays true for either cause instead of claiming "already
 * registered" about an address that is merely malformed.
 *
 * The backend answers every one of these with `VALIDATION_ERROR` and the field
 * in `details`; its message is English prose and is never rendered.
 */
const FIELD_MESSAGES: Record<keyof RegisterFormInputs, string> = {
  username: "Nama pengguna ini sudah dipakai. Coba yang lain.",
  email: "Email ini tidak bisa dipakai. Coba alamat lain, atau masuk jika sudah punya akun.",
  phone: "Nomor HP ini sudah terdaftar.",
  password: "Kata sandi ini tidak bisa dipakai.",
};

export default function Register() {
  const { signUp } = useSession();
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [showPassword, setShowPassword] = useState(false);
  const [buttonStatus, setButtonStatus] = useState<ButtonStatus>("idle");
  /**
   * `isSubmitting` disables the button, but only after a re-render — a double
   * tap inside that window fires the mutation twice. The second call would
   * register the same account again and be refused as a duplicate, showing
   * "email sudah terdaftar" to somebody whose account was just created.
   */
  const submitting = useRef(false);

  const {
    control,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<RegisterFormInputs>({
    defaultValues: {
      username: "",
      email: "",
      phone: "",
      password: "",
    },
  });

  const onSubmit = async (data: RegisterFormInputs) => {
    if (submitting.current) {
      return;
    }
    submitting.current = true;
    setSubmitError(null);
    setButtonStatus("loading");
    try {
      const result = await signUp({
        username: data.username.trim(),
        email: data.email.trim(),
        phoneNumber: toE164(data.phone),
        password: data.password,
      });
      // Registration issues no session until the emailed code is confirmed.
      setButtonStatus("success");
      replaceAuthStep(router, {
        pathname: "/verify-otp",
        params: { email: result.email },
      });
    } catch (error) {
      setButtonStatus("idle");
      if (error instanceof ApiError && error.code === "VALIDATION_ERROR") {
        let named = false;
        for (const [field, key] of Object.entries(FORM_FIELDS)) {
          if (error.fieldError(field)) {
            setError(key, { message: FIELD_MESSAGES[key] });
            named = true;
          }
        }
        if (named) {
          return;
        }
      }
      setSubmitError(describeError(error));
    } finally {
      submitting.current = false;
    }
  };

  return (
    <Screen
      edges={["top", "bottom"]}
      keyboardAvoiding
      dismissKeyboardOnTap
      header={
        <StyledLinearGradient
          colors={[colors.primary, colors.primaryVariant]}
          start={{ x: 0, y: 0 }}
          end={{ x: 1, y: 1 }}
          className="rounded-b-3xl px-5 pt-2 pb-6"
        >
          <HStack
            className="w-full items-center justify-between self-center"
            style={{ maxWidth: MaxContentWidth }}
          >
            <Pressable
              className="h-10 w-10 items-center justify-center rounded-full border border-background/35 bg-background/20"
              onPress={() => goBackOrReplace(router, "/welcome")}
              hitSlop={8}
              accessibilityRole="button"
              accessibilityLabel="Back to welcome"
            >
              <Ionicons name="arrow-back" size={20} color={colors.background} />
            </Pressable>

            <Box className="rounded-2xl bg-background p-1.5">
              <StyledImage
                source={require("@/assets/images/questly.png")}
                className="h-8 w-8"
                contentFit="contain"
                accessibilityLabel="Questly"
              />
            </Box>
          </HStack>
        </StyledLinearGradient>
      }
    >
            <View
              className="w-full grow self-center gap-5"
              style={{ maxWidth: MaxContentWidth }}
            >
              <VStack className="gap-1">
                <Heading size="3xl" bold className="tracking-tight text-foreground">
                  Create Account
                </Heading>
                <Text size="sm" className="leading-snug text-muted-foreground">
                  Buat akun Questly kamu dalam sekejap.
                </Text>
              </VStack>

              <SurfaceCard>
              <Controller
                control={control}
                name="username"
                rules={{
                  required: "Username wajib diisi",
                  // Measured on the trimmed value, because that is what is
                  // submitted: "   " is three characters and no name at all,
                  // and `minLength` on the raw string would let it through to a
                  // server refusal about a name the user did not type.
                  validate: (value) => {
                    const length = value.trim().length;
                    if (length < 2) {
                      return "Username minimal 2 karakter";
                    }
                    return true;
                  },
                }}
                render={({ field: { onChange, onBlur, value } }) => (
                  <Input
                    label="Username"
                    placeholder="Nama tampilan kamu"
                    maxLength={150}
                    autoCapitalize="none"
                    autoCorrect={false}
                    onBlur={onBlur}
                    onChangeText={onChange}
                    value={value}
                    error={errors.username?.message}
                    helperText="Ditampilkan pada quest dan lamaranmu"
                    leftAccessory={
                      <Ionicons
                        name="person-outline"
                        size={18}
                        color={colors.textSecondary}
                      />
                    }
                  />
                )}
              />

              <Controller
                control={control}
                name="email"
                rules={{
                  required: "Email wajib diisi",
                  pattern: {
                    value: EMAIL_PATTERN,
                    message: "Masukkan alamat email yang valid",
                  },
                  // The pattern accepts `a@b..com`, which no mail server routes
                  // and the server refuses. The 254-character ceiling needs no
                  // check here: `maxLength` on the input already enforces it.
                  validate: (value) =>
                    value.includes("..") ? "Masukkan alamat email yang valid" : true,
                }}
                render={({ field: { onChange, onBlur, value } }) => (
                  <Input
                    label="Email"
                    placeholder="nama@contoh.com"
                    keyboardType="email-address"
                    autoCapitalize="none"
                    autoCorrect={false}
                    autoComplete="email"
                    maxLength={254}
                    onBlur={onBlur}
                    onChangeText={onChange}
                    value={value}
                    error={errors.email?.message}
                    leftAccessory={
                      <Ionicons
                        name="mail-outline"
                        size={18}
                        color={colors.textSecondary}
                      />
                    }
                  />
                )}
              />

              <Controller
                control={control}
                name="phone"
                rules={{
                  required: "Nomor HP wajib diisi",
                  // Validated in the form that is actually submitted, not the
                  // one typed: `0812…` and `+62 812-…` are both fine here, and
                  // the rule is the server's own.
                  validate: (value) =>
                    E164_INDONESIAN.test(toE164(value))
                      ? true
                      : "Masukkan nomor HP Indonesia yang valid",
                }}
                render={({ field: { onChange, onBlur, value } }) => (
                  <Input
                    label="Phone number"
                    placeholder="0812 3456 7890"
                    keyboardType="phone-pad"
                    autoComplete="tel"
                    onBlur={onBlur}
                    onChangeText={onChange}
                    value={value}
                    error={errors.phone?.message}
                    helperText="Disimpan sebagai +62…; digunakan untuk menghubungimu terkait quest"
                    leftAccessory={
                      <Ionicons
                        name="call-outline"
                        size={18}
                        color={colors.textSecondary}
                      />
                    }
                  />
                )}
              />

              <Controller
                control={control}
                name="password"
                rules={{
                  required: "Kata sandi wajib diisi",
                  validate: (value) => {
                    if (value.length < 8) {
                      return "Kata sandi minimal 8 karakter";
                    }
                    if (utf8Length(value) > 72) {
                      return "Kata sandi terlalu panjang";
                    }
                    if (!/[A-Za-z]/.test(value) || !/\d/.test(value)) {
                      return "Kata sandi harus mengandung minimal satu huruf dan satu angka";
                    }
                    return true;
                  },
                }}
                render={({ field: { onChange, onBlur, value } }) => (
                  <Input
                    label="Password"
                    placeholder="••••••••"
                    secureTextEntry={!showPassword}
                    autoCapitalize="none"
                    autoComplete="new-password"
                    onBlur={onBlur}
                    onChangeText={onChange}
                    value={value}
                    error={errors.password?.message}
                    helperText="Minimal 8 karakter, terdiri dari huruf dan angka"
                    leftAccessory={
                      <Ionicons
                        name="lock-closed-outline"
                        size={18}
                        color={colors.textSecondary}
                      />
                    }
                    rightAccessory={
                      <Pressable
                        onPress={() => setShowPassword((current) => !current)}
                        hitSlop={8}
                        accessibilityRole="button"
                        accessibilityLabel={
                          showPassword ? "Hide password" : "Show password"
                        }
                      >
                        <Ionicons
                          name={showPassword ? "eye-off-outline" : "eye-outline"}
                          size={18}
                          color={colors.textSecondary}
                        />
                      </Pressable>
                    }
                  />
                )}
              />

                {submitError ? <SubmitError message={submitError} /> : null}

                <Button
                  text="Create Account"
                  status={buttonStatus}
                  disabled={isSubmitting || buttonStatus !== "idle"}
                  onPress={() => handleSubmit(onSubmit)()}
                />
              </SurfaceCard>

              <Pressable
                className="mt-auto items-center pt-8 pb-1"
                onPress={() => replaceAuthStep(router, "/login")}
                accessibilityRole="button"
                accessibilityLabel="Log in instead"
              >
                <Text
                  size="xs"
                  className="text-center leading-snug text-tertiary-foreground"
                >
                  Sudah punya akun?{" "}
                  <Text size="xs" className="font-semibold text-primary">
                    Log in
                  </Text>
                </Text>
              </Pressable>
            </View>
    </Screen>
  );
}
