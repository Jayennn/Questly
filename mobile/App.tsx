import { StatusBar } from "expo-status-bar";
import { SafeAreaView, StyleSheet, Text, View } from "react-native";

export default function App() {
  return (
    <SafeAreaView style={styles.screen}>
      <StatusBar style="dark" />
      <View style={styles.card}>
        <Text style={styles.eyebrow}>Questly</Text>
        <Text style={styles.title}>Development baseline ready</Text>
        <Text style={styles.body}>
          This Phase 0 shell contains no quest features. The Quest Giver and
          Adventurer interfaces are implemented in a later phase.
        </Text>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  screen: {
    flex: 1,
    justifyContent: "center",
    padding: 16,
    backgroundColor: "#f3f7f4",
  },
  card: {
    padding: 24,
    borderWidth: 1,
    borderColor: "#d6e2d9",
    borderRadius: 16,
    backgroundColor: "#ffffff",
  },
  eyebrow: {
    color: "#287a45",
    fontSize: 12,
    fontWeight: "700",
    letterSpacing: 1.5,
    textTransform: "uppercase",
  },
  title: {
    marginTop: 12,
    marginBottom: 8,
    color: "#17231c",
    fontSize: 28,
    fontWeight: "700",
    lineHeight: 34,
  },
  body: {
    color: "#17231c",
    fontSize: 16,
    lineHeight: 24,
  },
});
