import { SubmitError } from "@/components/feedback";
import { Screen, SurfaceCard } from "@/components/layout";
import { Stagger } from "@/components/motion/stagger";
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
import { useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { View } from "react-native";

interface LoginFormInputs {
  email: string;
  password: string;
}

export default function Login() {
  const { signIn } = useSession();
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [showPassword, setShowPassword] = useState(false);
  const [buttonStatus, setButtonStatus] = useState<ButtonStatus>("idle");

  const {
    control,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormInputs>({
    defaultValues: { email: "", password: "" },
  });

  const onSubmit = async (data: LoginFormInputs) => {
    setSubmitError(null);
    setButtonStatus("loading");
    try {
      await signIn(data.email.trim(), data.password);
      // The root layout's auth gate redirects once the session flips to
      // signedIn, so there is no navigation here — two places deciding where to
      // go is how a user ends up bounced back to the login screen.
      setButtonStatus("success");
    } catch (error) {
      if (error instanceof ApiError && error.code === "EMAIL_NOT_VERIFIED") {
        setButtonStatus("idle");
        replaceAuthStep(router, {
          pathname: "/verify-otp",
          params: { email: data.email.trim() },
        });
        return;
      }
      setSubmitError(describeError(error));
      setButtonStatus("idle");
    }
  };

  const goBack = () => {
    goBackOrReplace(router, "/welcome");
  };

  return (
    <Screen
      edges={["top", "bottom"]}
      keyboardAvoiding
      dismissKeyboardOnTap
      header={
        /*
          The blue band is the continuation of the welcome screen's gradient,
          and it sits above the scroll body so the way back never scrolls off.
        */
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
              onPress={goBack}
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
            {/*
              The same content ceiling the welcome screen uses. On a tablet a
              1000 dp-wide text field is a line of copy nobody can scan, and the
              form is the last place to make someone's eye travel.
            */}
            <View
              className="w-full grow self-center gap-5"
              style={{ maxWidth: MaxContentWidth }}
            >
              <VStack className="gap-1">
                <Heading size="3xl" bold className="tracking-tight text-foreground">
                  Log In
                </Heading>
                <Text size="sm" className="leading-snug text-muted-foreground">
                  Masuk ke akun Questly kamu.
                </Text>
              </VStack>

              <SurfaceCard>
                <Stagger index={0}>
                  <Controller
                    control={control}
                    name="email"
                  rules={{
                    required: "Email wajib diisi",
                    pattern: {
                      value: /^[^\s@]+@[^\s@]+\.[^\s@]+$/,
                      message: "Masukkan alamat email yang valid",
                    },
                  }}
                  render={({ field: { onChange, onBlur, value } }) => (
                    <Input
                      label="Email"
                      placeholder="nama@contoh.com"
                      keyboardType="email-address"
                      autoCapitalize="none"
                      autoCorrect={false}
                      autoComplete="email"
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
                </Stagger>

                <Stagger index={1}>
                  <Controller
                    control={control}
                    name="password"
                  rules={{
                    required: "Kata sandi wajib diisi",
                    minLength: {
                      value: 8,
                      message: "Kata sandi minimal 8 karakter",
                    },
                  }}
                  render={({ field: { onChange, onBlur, value } }) => (
                    <Input
                      label="Password"
                      placeholder="••••••••"
                      secureTextEntry={!showPassword}
                      autoCapitalize="none"
                      autoComplete="current-password"
                      onBlur={onBlur}
                      onChangeText={onChange}
                      value={value}
                      error={errors.password?.message}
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
                </Stagger>

                {submitError ? (
                  <Stagger index={2} exit>
                    <SubmitError message={submitError} />
                  </Stagger>
                ) : null}

                <Button
                  text="Log In"
                  status={buttonStatus}
                  disabled={isSubmitting || buttonStatus !== "idle"}
                  onPress={() => handleSubmit(onSubmit)()}
                  icon={
                    <Ionicons
                      name="log-in-outline"
                      size={18}
                      color={colors.background}
                    />
                  }
                />
              </SurfaceCard>
  
              {/*
                `mt-auto` against the scroll view's `grow`: the form sits under the
                header where a thumb expects it, and the prompt to register is
                pinned to the bottom of whatever space is left, so a tall screen is
                not a form followed by half a page of nothing.
              */}
              <Pressable
                className="mt-auto items-center pt-8 pb-1"
                onPress={() => replaceAuthStep(router, "/register")}
                accessibilityRole="button"
                accessibilityLabel="Create an account"
              >
                <Text
                  size="xs"
                  className="text-center leading-snug text-tertiary-foreground"
                >
                  Belum punya akun?{" "}
                  <Text size="xs" className="font-semibold text-primary">
                    Create Account
                  </Text>
                </Text>
              </Pressable>
            </View>
    </Screen>
  );
}
