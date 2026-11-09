import { Button } from "@/components/ui/button";
import { colors, Fonts } from "@/constants/theme";
import { Image } from "expo-image";
import { router } from "expo-router";
import { View, Text, StyleSheet } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

export default function Index() {
  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.content}>
        {/* Decorative / Hero Graphic */}
        <View style={styles.heroContainer}>
          <Image
            source={require("@/assets/images/questly.png")}
            style={styles.heroImage}
            contentFit="contain"
          />
          <Text style={styles.title}>Questly</Text>
          <Text style={styles.tagline}>Kamu malas? Jadikan misi aja!</Text>
        </View>

        {/* Action Button Section */}
        <View style={styles.actionContainer}>
          <Button text="Log In" onPress={() => router.push("/login")} />
        </View>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: "#ffffff",
  },
  content: {
    flex: 1,
    paddingHorizontal: 24,
    justifyContent: "space-between",
    paddingTop: 48,
    paddingBottom: 24,
  },
  heroContainer: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  heroImage: {
    width: 140,
    height: 140,
    marginBottom: 20,
  },
  title: {
    fontSize: 64,
    fontWeight: "700",
    color: colors.textPrimary,
    fontFamily: Fonts.sans,
    letterSpacing: -1.8,
    lineHeight: 76,
    textAlign: "center",
  },
  tagline: {
    fontSize: 16,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts.sans,
    textAlign: "center",
    marginBottom: 8,
  },
  actionContainer: {
    width: "100%",
    gap: 12,
  },
});
