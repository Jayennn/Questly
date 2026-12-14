import { Button } from "@/components/ui/button";
import { Heading } from "@/components/ui/heading";
import { Input } from "@/components/ui/input";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { ApiError, describeError } from "@/lib/api";
import {
  AccountCreatedButNotSignedIn,
  useSession,
} from "@/lib/session-provider";
import { router } from "expo-router";
import { useRef, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { Keyboard, KeyboardAvoidingView, Platform, ScrollView } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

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
    try {
      await signUp({
        username: data.username.trim(),
        email: data.email.trim(),
        phoneNumber: toE164(data.phone),
        password: data.password,
      });
      // The root layout's auth gate redirects once the session flips to
      // signedIn, so there is no navigation here — two places deciding where to
      // go is how a user ends up bounced back to this screen.
    } catch (error) {
      // The account was created but the sign-in that follows it failed. Retrying
      // this form would only answer "that email is taken", so point at the login
      // screen — the password they just chose is the one that works.
      if (error instanceof AccountCreatedButNotSignedIn) {
        setSubmitError(
          "Akun kamu sudah dibuat, tapi masuk otomatis gagal. Masuk dengan email dan kata sandi tadi.",
        );
        return;
      }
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
    <SafeAreaView className="flex-1 bg-background">
      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : "height"}
        className="flex-1"
      >
        <Pressable className="flex-1" onPress={Keyboard.dismiss}>
          <ScrollView
            contentContainerClassName="grow justify-center px-6 pt-12 pb-6"
            keyboardShouldPersistTaps="handled"
            showsVerticalScrollIndicator={false}
          >
            <Heading
              size="3xl"
              bold
              className="mb-7 text-center tracking-tight text-foreground"
            >
              Create Account
            </Heading>

            <VStack space="sm" className="w-full">
              <Controller
                control={control}
                name="username"
                rules={{
                  required: "Username is required",
                  // Measured on the trimmed value, because that is what is
                  // submitted: "   " is three characters and no name at all,
                  // and `minLength` on the raw string would let it through to a
                  // server refusal about a name the user did not type.
                  validate: (value) => {
                    const length = value.trim().length;
                    if (length < 2) {
                      return "Username must be at least 2 characters";
                    }
                    return true;
                  },
                }}
                render={({ field: { onChange, onBlur, value } }) => (
                  <Input
                    label="Username"
                    placeholder="Your display name"
                    maxLength={150}
                    autoCapitalize="none"
                    autoCorrect={false}
                    onBlur={onBlur}
                    onChangeText={onChange}
                    value={value}
                    error={errors.username?.message}
                    helperText="Shown on your quests and applications"
                  />
                )}
              />

              <Controller
                control={control}
                name="email"
                rules={{
                  required: "Email is required",
                  pattern: {
                    value: EMAIL_PATTERN,
                    message: "Enter a valid email address",
                  },
                  // The pattern accepts `a@b..com`, which no mail server routes
                  // and the server refuses. The 254-character ceiling needs no
                  // check here: `maxLength` on the input already enforces it.
                  validate: (value) =>
                    value.includes("..") ? "Enter a valid email address" : true,
                }}
                render={({ field: { onChange, onBlur, value } }) => (
                  <Input
                    label="Email"
                    placeholder="name@example.com"
                    keyboardType="email-address"
                    autoCapitalize="none"
                    autoCorrect={false}
                    autoComplete="email"
                    maxLength={254}
                    onBlur={onBlur}
                    onChangeText={onChange}
                    value={value}
                    error={errors.email?.message}
                  />
                )}
              />

              <Controller
                control={control}
                name="phone"
                rules={{
                  required: "Phone number is required",
                  // Validated in the form that is actually submitted, not the
                  // one typed: `0812…` and `+62 812-…` are both fine here, and
                  // the rule is the server's own.
                  validate: (value) =>
                    E164_INDONESIAN.test(toE164(value))
                      ? true
                      : "Enter a valid Indonesian phone number",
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
                    helperText="Saved as +62…; used to contact you about a quest"
                  />
                )}
              />

              <Controller
                control={control}
                name="password"
                rules={{
                  required: "Password is required",
                  validate: (value) => {
                    if (value.length < 8) {
                      return "Password must be at least 8 characters";
                    }
                    if (utf8Length(value) > 72) {
                      return "Password is too long";
                    }
                    if (!/[A-Za-z]/.test(value) || !/\d/.test(value)) {
                      return "Password needs at least one letter and one digit";
                    }
                    return true;
                  },
                }}
                render={({ field: { onChange, onBlur, value } }) => (
                  <Input
                    label="Password"
                    placeholder="••••••••"
                    secureTextEntry
                    autoCapitalize="none"
                    autoComplete="new-password"
                    onBlur={onBlur}
                    onChangeText={onChange}
                    value={value}
                    error={errors.password?.message}
                    helperText="At least 8 characters, with a letter and a digit"
                  />
                )}
              />

              {submitError ? (
                <Text
                  size="sm"
                  className="text-center text-destructive"
                  accessibilityRole="alert"
                >
                  {submitError}
                </Text>
              ) : null}

              <VStack space="md" className="mt-3">
                <Button
                  text={isSubmitting ? "Creating account…" : "Create Account"}
                  disabled={isSubmitting}
                  onPress={() => handleSubmit(onSubmit)()}
                />

                <Pressable
                  className="items-center py-1"
                  onPress={() => router.replace("/login")}
                  accessibilityRole="button"
                  accessibilityLabel="Log in instead"
                >
                  <Text
                    size="xs"
                    className="mt-1 text-center leading-snug text-tertiary-foreground"
                  >
                    Already have an account?{" "}
                    <Text size="xs" className="font-semibold text-primary">
                      Log in
                    </Text>
                  </Text>
                </Pressable>
              </VStack>
            </VStack>
          </ScrollView>
        </Pressable>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}
