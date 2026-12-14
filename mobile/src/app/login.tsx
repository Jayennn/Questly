import { Button } from "@/components/ui/button";
import { Heading } from "@/components/ui/heading";
import { Input } from "@/components/ui/input";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { describeError } from "@/lib/api";
import { useSession } from "@/lib/session-provider";
import { Image } from "expo-image";
import { router } from "expo-router";
import { useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { Keyboard, KeyboardAvoidingView, Platform, ScrollView } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

interface LoginFormInputs {
  email: string;
  password: string;
}

export default function Login() {
  const { signIn } = useSession();
  const [submitError, setSubmitError] = useState<string | null>(null);

  const {
    control,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormInputs>({
    defaultValues: { email: "", password: "" },
  });

  const onSubmit = async (data: LoginFormInputs) => {
    setSubmitError(null);
    try {
      await signIn(data.email.trim(), data.password);
      // The root layout's auth gate redirects once the session flips to
      // signedIn, so there is no navigation here — two places deciding where to
      // go is how a user ends up bounced back to the login screen.
    } catch (error) {
      setSubmitError(describeError(error));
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
              Log In
            </Heading>

            <VStack space="sm" className="w-full">
              {/* Email Field */}
              <Controller
                control={control}
                name="email"
                rules={{
                  required: "Email is required",
                  pattern: {
                    value: /^[^\s@]+@[^\s@]+\.[^\s@]+$/,
                    message: "Enter a valid email address",
                  },
                }}
                render={({ field: { onChange, onBlur, value } }) => (
                  <Input
                    label="Email"
                    placeholder="name@example.com"
                    keyboardType="email-address"
                    autoCapitalize="none"
                    autoCorrect={false}
                    onBlur={onBlur}
                    onChangeText={onChange}
                    value={value}
                    error={errors.email?.message}
                  />
                )}
              />

              {/* Password Field */}
              <Controller
                control={control}
                name="password"
                rules={{
                  required: "Password is required",
                  minLength: {
                    value: 8,
                    message: "Password must be at least 8 characters",
                  },
                }}
                render={({ field: { onChange, onBlur, value } }) => (
                  <Input
                    label="Password"
                    placeholder="••••••••"
                    secureTextEntry
                    autoCapitalize="none"
                    onBlur={onBlur}
                    onChangeText={onChange}
                    value={value}
                    error={errors.password?.message}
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
                  text={isSubmitting ? "Logging in…" : "Log In"}
                  disabled={isSubmitting}
                  onPress={() => handleSubmit(onSubmit)()}
                />
                <Button
                  variant="dark"
                  disabled
                  onPress={() => {}}
                  icon={
                    <Image
                      source={require("@/assets/images/google-logo.png")}
                      style={{ width: 20, height: 20 }}
                      contentFit="contain"
                    />
                  }
                  text="Continue with Google"
                  accessibilityHint="Google sign-in is not available yet"
                />
                <Text
                  size="xs"
                  className="-mt-0.5 text-center leading-snug text-muted-foreground"
                >
                  Google sign-in is coming soon. Use your email and password for
                  now.
                </Text>
                <Pressable
                  className="items-center py-1"
                  onPress={() => router.push("/register")}
                  accessibilityRole="button"
                  accessibilityLabel="Create an account"
                >
                  <Text
                    size="xs"
                    className="mt-1 text-center leading-snug text-tertiary-foreground"
                  >
                    Don&apos;t have an account?{" "}
                    <Text size="xs" className="font-semibold text-primary">
                      Create one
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
