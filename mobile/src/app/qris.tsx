import { Fonts } from "@/constants/theme";
import { Image } from "expo-image";
import { LinearGradient } from "expo-linear-gradient";
import { router } from "expo-router";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

const INSTRUCTIONS = [
  "Save the QRIS code shown above.",
  "Open your mobile banking app.",
  "Scan or upload the QRIS code on your mobile banking app.",
  "Enter your PIN to confirm the payment. Your top-up is done!",
];

export default function QrisScreen() {
  const handleCancel = () => {
    router.replace("/(tabs)");
  };

  const handleSaveQris = () => {
    console.log("Saving QRIS image");
  };

  return (
    <SafeAreaView style={styles.safeArea} edges={["top", "bottom"]}>
      <ScrollView
        style={styles.container}
        contentContainerStyle={styles.contentContainer}
        showsVerticalScrollIndicator={false}
      >
        {/* Top Header */}
        <View style={styles.header}>
          <Pressable
            style={styles.backButton}
            onPress={() => router.back()}
            hitSlop={8}
          >
            <Text style={styles.backArrow}>←</Text>
          </Pressable>
          <Text style={styles.headerTitle}>Top Up Saldo</Text>
        </View>

        {/* Center Section: QRIS Card & Instructions */}
        <View style={styles.centerSection}>
          {/* QRIS Code & Save Pill */}
          <View style={styles.qrWrapper}>
            <Image
              source={require("@/assets/images/qris-code.png")}
              style={styles.qrImage}
              contentFit="contain"
            />
            <Pressable style={styles.savePill} onPress={handleSaveQris}>
              <Text style={styles.savePillText}>Save QRIS Mode</Text>
            </Pressable>
          </View>

          {/* Detailed Top-Up Instructions */}
          <View style={styles.instructionsContainer}>
            <Text style={styles.instructionsHeader}>
              Detailed Top-Up Instructions
            </Text>

            <View style={styles.stepList}>
              {INSTRUCTIONS.map((step, index) => (
                <View key={step} style={styles.stepItem}>
                  <View style={styles.stepBadge}>
                    <Text style={styles.stepBadgeText}>{index + 1}</Text>
                  </View>
                  <Text style={styles.stepText}>{step}</Text>
                </View>
              ))}
            </View>
          </View>
        </View>

        {/* Bottom Section: Cancel Top Up Button */}
        <View style={styles.bottomSection}>
          <Pressable
            onPress={handleCancel}
            style={({ pressed }) => [
              styles.cancelButtonWrapper,
              pressed && { opacity: 0.9 },
            ]}
          >
            <LinearGradient
              colors={["#056DFF", "#3884FF"]}
              start={{ x: 0, y: 1 }}
              end={{ x: 0, y: 0 }}
              style={styles.cancelButton}
            >
              <View style={styles.innerShadow} pointerEvents="none" />
              <Text style={styles.cancelButtonText}>Cancel Top Up</Text>
            </LinearGradient>
          </Pressable>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: "#ffffff",
  },
  container: {
    flex: 1,
    backgroundColor: "#ffffff",
  },
  contentContainer: {
    flexGrow: 1,
    paddingHorizontal: 20,
    paddingTop: 8,
    paddingBottom: 32,
    gap: 20,
    justifyContent: "space-between",
  },
  // Header
  header: {
    width: "100%",
    flexDirection: "row",
    alignItems: "center",
    gap: 14,
    paddingVertical: 4,
  },
  backButton: {
    width: 38,
    height: 38,
    borderRadius: 19,
    backgroundColor: "#056DFF",
    alignItems: "center",
    justifyContent: "center",
  },
  backArrow: {
    color: "#ffffff",
    fontSize: 16,
    fontWeight: "700",
    fontFamily: Fonts?.sans,
  },
  headerTitle: {
    color: "#1e1e1e",
    fontSize: 20,
    fontWeight: "500",
    fontFamily: Fonts?.sans,
    letterSpacing: -0.4,
    lineHeight: 24,
  },
  // Center Section
  centerSection: {
    width: "100%",
    alignItems: "center",
    gap: 24,
  },
  qrWrapper: {
    alignItems: "center",
    gap: 12,
  },
  qrImage: {
    width: 206,
    height: 207,
    borderRadius: 5,
    borderWidth: 1,
    borderColor: "#d3e6fa",
    backgroundColor: "#ffffff",
  },
  savePill: {
    paddingVertical: 6,
    paddingHorizontal: 12,
    borderRadius: 9999,
    borderWidth: 1,
    borderColor: "#399bfc",
    backgroundColor: "#ffffff",
    alignItems: "center",
    justifyContent: "center",
  },
  savePillText: {
    fontSize: 10,
    fontWeight: "normal",
    color: "#000000",
    fontFamily: Fonts?.sans,
    letterSpacing: -0.4,
    lineHeight: 12,
    textAlign: "center",
  },
  // Instructions
  instructionsContainer: {
    width: "100%",
    gap: 12,
    marginTop: 48,
    // alignItems: "center",
  },
  instructionsHeader: {
    fontSize: 10,
    fontWeight: "500",
    color: "#000000",
    fontFamily: Fonts?.sans,
    letterSpacing: -0.4,
    // textAlign: "center",
  },
  stepList: {
    gap: 10,
  },
  stepItem: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
  },
  stepBadge: {
    width: 14,
    height: 14,
    borderRadius: 7,
    backgroundColor: "#056DFF",
    alignItems: "center",
    justifyContent: "center",
  },
  stepBadgeText: {
    fontSize: 8,
    fontWeight: "600",
    color: "#ffffff",
    fontFamily: Fonts?.sans,
    textAlign: "center",
  },
  stepText: {
    fontSize: 10,
    fontWeight: "normal",
    color: "#000000",
    fontFamily: Fonts?.sans,
    letterSpacing: -0.4,
    lineHeight: 12,
  },
  // Bottom Section
  bottomSection: {
    width: "100%",
    alignItems: "center",
  },
  cancelButtonWrapper: {
    width: "100%",
  },
  cancelButton: {
    width: "100%",
    height: 46,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: "#045EDE",
    alignItems: "center",
    justifyContent: "center",
    paddingVertical: 14,
    paddingHorizontal: 24,
    overflow: "hidden",
  },
  innerShadow: {
    position: "absolute",
    top: 0,
    left: 0,
    right: 0,
    height: 2.3,
    borderRadius: 999,
    backgroundColor: "#619EFF",
  },
  cancelButtonText: {
    color: "#ffffff",
    fontSize: 14,
    fontWeight: "500",
    fontFamily: Fonts?.sans,
    letterSpacing: -0.56,
    lineHeight: 22,
  },
});
