import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { colors } from "@/constants/theme";
import { router } from "expo-router";
import { Controller, useForm } from "react-hook-form";
import {
  Keyboard,
  KeyboardAvoidingView,
  Platform,
  StyleSheet,
  Text,
  TouchableWithoutFeedback,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Image } from "expo-image";

interface LoginFormInputs {
  email: string;
  password: string;
}

export default function Login() {
  const {
    control,
    handleSubmit,
    formState: { errors },
  } = useForm<LoginFormInputs>({
    defaultValues: {
      email: "",
      password: "",
    },
  });

  const onSubmit = (data: LoginFormInputs) => {
    console.log("Login submitted:", data);
    router.replace("/(tabs)");
  };

  return (
    <SafeAreaView style={styles.container}>
      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : "height"}
        style={styles.keyboardView}
      >
        <TouchableWithoutFeedback onPress={Keyboard.dismiss}>
          <View style={styles.content}>
            <Text style={styles.header}>Log In</Text>

            <View style={styles.form}>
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

              <View style={styles.buttonContainer}>
                <Button
                  text="Log In"
                  onPress={() => handleSubmit(onSubmit)()}
                />
                <Button
                  variant="dark"
                  onPress={() => router.replace("/(tabs)")}
                  icon={
                    <Image
                      source={require("@/assets/images/google-logo.png")}
                      style={{ width: 20, height: 20 }}
                      contentFit="contain"
                    />
                  }
                  text="Continue with Google"
                />
                <Text style={styles.footerText}>
                  Need an account?{" "}
                  <Text style={styles.footerLink}>Sign up</Text>
                </Text>
              </View>
            </View>
          </View>
        </TouchableWithoutFeedback>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: colors.background,
  },
  keyboardView: {
    flex: 1,
  },
  content: {
    flex: 1,
    paddingHorizontal: 24,
    paddingTop: 48,
    paddingBottom: 24,
    justifyContent: "center",
  },
  header: {
    fontSize: 40,
    fontWeight: "700",
    color: colors.textPrimary,
    marginBottom: 32,
    letterSpacing: -1,
    textAlign: "center",
  },
  form: {
    width: "100%",
    gap: 8,
  },
  buttonContainer: {
    marginTop: 12,
    gap: 12,
  },
  footerText: {
    textAlign: "center",
    color: "#888888",
    fontSize: 14,
    marginTop: 4,
  },
  footerLink: {
    color: "#056DFF",
    fontWeight: "600",
  },
});
