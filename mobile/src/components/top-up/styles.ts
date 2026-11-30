import { Fonts } from "@/constants/theme";
import { StyleSheet } from "react-native";

/**
 * The top-up screen's palette and layout, shared by its parts.
 *
 * The screen is a coordinator over the amount panel and the payment view, and both
 * draw with these tokens — one sheet is what keeps them looking like one screen.
 */

export const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: "#ffffff",
  },
  keyboardView: {
    flex: 1,
  },
  container: {
    flex: 1,
  },
  contentContainer: {
    flexGrow: 1,
    paddingHorizontal: 24,
    paddingBottom: 24,
  },
  header: {
    flexDirection: "row",
    alignItems: "center",
    paddingVertical: 16,
    gap: 12,
  },
  backButton: {
    width: 32,
    height: 32,
    alignItems: "center",
    justifyContent: "center",
  },
  backArrow: {
    fontSize: 22,
    color: "#1e1e1e",
  },
  headerTitle: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 18,
    color: "#1e1e1e",
  },
  centerSection: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    gap: 12,
  },
  amountInput: {
    fontFamily: Fonts.sans,
    fontWeight: "700",
    fontSize: 40,
    color: "#1e1e1e",
    width: "100%",
    paddingVertical: 8,
    // Also in the style, not only as a prop: the prop alone does not reach the
    // web input, so the figure rendered flush left in the browser build.
    textAlign: "center",
    // The browser draws a focus ring around a full-width field, which reads as a
    // box around a number that is already the only thing on screen. The field
    // takes focus automatically, so that ring is the first thing seen.
    outlineWidth: 0,
  },
  hint: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#8e8e93",
    textAlign: "center",
    paddingHorizontal: 16,
  },
  qrSection: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
    paddingTop: 8,
  },
  amountLabel: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#8e8e93",
  },
  amountValue: {
    fontFamily: Fonts.sans,
    fontWeight: "700",
    fontSize: 30,
    color: "#1e1e1e",
  },
  qrFrame: {
    marginTop: 16,
    padding: 12,
    borderRadius: 20,
    backgroundColor: "#f2f2f7",
    alignItems: "center",
    justifyContent: "center",
    minWidth: 236,
    minHeight: 236,
  },
  qrImage: {
    width: 212,
    height: 212,
  },
  channel: {
    marginTop: 4,
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 12,
    color: "#8e8e93",
    letterSpacing: 0.5,
  },
  qrHint: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#8e8e93",
    textAlign: "center",
    lineHeight: 19,
    paddingHorizontal: 12,
    marginTop: 4,
  },
  sandboxNote: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 6,
    backgroundColor: "#fff7e6",
    borderRadius: 12,
    paddingVertical: 10,
    paddingHorizontal: 12,
    marginTop: 4,
  },
  sandboxText: {
    flex: 1,
    fontFamily: Fonts.sans,
    fontSize: 12,
    lineHeight: 17,
    color: "#8a5300",
  },
  waiting: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    marginTop: 8,
  },
  waitingText: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#056DFF",
  },
  paidBox: {
    alignItems: "center",
    gap: 8,
    paddingVertical: 32,
  },
  paidTitle: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 18,
    color: "#1e1e1e",
  },
  paidBody: {
    fontFamily: Fonts.sans,
    fontSize: 14,
    color: "#8e8e93",
    textAlign: "center",
    paddingHorizontal: 24,
  },
  devButton: {
    alignItems: "center",
    paddingVertical: 12,
  },
  devText: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#8e8e93",
    textDecorationLine: "underline",
  },
  bottomSection: {
    gap: 16,
  },
  pillsRow: {
    flexDirection: "row",
    gap: 8,
  },
  pill: {
    flex: 1,
    paddingVertical: 10,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: "#ededed",
    alignItems: "center",
  },
  pillActive: {
    backgroundColor: "#056DFF",
    borderColor: "#056DFF",
  },
  pillText: {
    fontFamily: Fonts.sans,
    fontWeight: "500",
    fontSize: 13,
    color: "#1e1e1e",
  },
  pillTextActive: {
    color: "#ffffff",
  },
  error: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#ff3b30",
    textAlign: "center",
  },
  wrapper: {
    width: "100%",
  },
  gradientButton: {
    height: 54,
    borderRadius: 999,
    alignItems: "center",
    justifyContent: "center",
    overflow: "hidden",
  },
  innerShadow: {
    ...StyleSheet.absoluteFill,
  },
  buttonText: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 16,
    color: "#ffffff",
  },
});
