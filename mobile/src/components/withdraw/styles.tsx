import { Fonts } from "@/constants/theme";
import { StyleSheet, Text, View } from "react-native";

/**
 * The withdrawal screen's palette and layout, shared by its parts.
 *
 * The screen is now a coordinator over four components — the amount panel, the
 * destination picker, the add-account form and the status view — and each of
 * them draws with these tokens. One sheet rather than one per component is what
 * keeps the four looking like one screen.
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
    gap: 12,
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
  balanceLine: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#8e8e93",
    textAlign: "center",
  },
  centerSection: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    gap: 12,
    paddingVertical: 12,
  },
  amountInput: {
    fontFamily: Fonts.sans,
    fontWeight: "700",
    fontSize: 40,
    color: "#1e1e1e",
    width: "100%",
    paddingVertical: 8,
    textAlign: "center",
    outlineWidth: 0,
  },
  hint: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#8e8e93",
    textAlign: "center",
    paddingHorizontal: 16,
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
  summary: {
    borderRadius: 16,
    backgroundColor: "#f7f8fa",
    paddingVertical: 4,
    paddingHorizontal: 16,
  },
  summaryRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingVertical: 8,
  },
  summaryRowTotal: {
    borderTopWidth: 1,
    borderTopColor: "#e5e7eb",
  },
  summaryLabel: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#8e8e93",
  },
  summaryLabelTotal: {
    fontWeight: "600",
    color: "#1e1e1e",
  },
  summaryValue: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#1e1e1e",
  },
  summaryValueTotal: {
    fontWeight: "700",
  },
  fieldGroup: {
    gap: 8,
  },
  label: {
    fontFamily: Fonts.sans,
    fontSize: 12,
    color: "#8e8e93",
  },
  bankGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  chip: {
    paddingVertical: 8,
    paddingHorizontal: 14,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: "#ededed",
  },
  field: {
    borderWidth: 1,
    borderColor: "#ededed",
    borderRadius: 14,
    paddingHorizontal: 16,
    paddingVertical: 14,
    fontFamily: Fonts.sans,
    fontSize: 15,
    color: "#1e1e1e",
    outlineWidth: 0,
  },
  fieldHint: {
    fontFamily: Fonts.sans,
    fontSize: 12,
    color: "#8e8e93",
  },
  accountList: {
    gap: 8,
  },
  accountRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    borderWidth: 1,
    borderColor: "#ededed",
    borderRadius: 14,
    paddingHorizontal: 16,
    paddingVertical: 12,
  },
  accountRowActive: {
    borderColor: "#056DFF",
    backgroundColor: "rgba(5, 109, 255, 0.06)",
  },
  accountMain: {
    gap: 2,
  },
  accountBank: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 14,
    color: "#1e1e1e",
  },
  accountNumber: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#1e1e1e",
    letterSpacing: 0.5,
  },
  accountHolder: {
    fontFamily: Fonts.sans,
    fontSize: 12,
    color: "#8e8e93",
  },
  addToggle: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 13,
    color: "#056DFF",
    paddingVertical: 4,
  },
  secondaryButton: {
    borderWidth: 1,
    borderColor: "#056DFF",
    borderRadius: 14,
    paddingVertical: 14,
    alignItems: "center",
    marginTop: 4,
  },
  secondaryButtonText: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 15,
    color: "#056DFF",
  },
  error: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#ff3b30",
    textAlign: "center",
  },
  statusSection: {
    alignItems: "center",
    gap: 8,
    paddingVertical: 24,
  },
  statusTitle: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 18,
    color: "#1e1e1e",
  },
  statusBody: {
    fontFamily: Fonts.sans,
    fontSize: 14,
    color: "#8e8e93",
    textAlign: "center",
    paddingHorizontal: 24,
  },
  failureCode: {
    fontFamily: Fonts.sans,
    fontSize: 11,
    color: "#8e8e93",
    letterSpacing: 0.5,
  },
  sandbox: {
    gap: 8,
  },
  sandboxNote: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 6,
    backgroundColor: "#fff7e6",
    borderRadius: 12,
    paddingVertical: 10,
    paddingHorizontal: 12,
  },
  sandboxText: {
    flex: 1,
    fontFamily: Fonts.sans,
    fontSize: 12,
    lineHeight: 17,
    color: "#8a5300",
  },
  sandboxActions: {
    alignItems: "center",
  },
  devButton: {
    alignItems: "center",
    paddingVertical: 8,
  },
  devText: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#8e8e93",
    textDecorationLine: "underline",
  },
  centered: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    gap: 10,
    paddingHorizontal: 32,
  },
  centeredTitle: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 18,
    color: "#1e1e1e",
  },
  centeredBody: {
    fontFamily: Fonts.sans,
    fontSize: 14,
    lineHeight: 20,
    color: "#8e8e93",
    textAlign: "center",
  },
  centeredStatus: {
    fontFamily: Fonts.sans,
    fontSize: 12,
    color: "#8e8e93",
  },
  centeredButton: {
    marginTop: 8,
    paddingVertical: 12,
    paddingHorizontal: 24,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: "#ededed",
  },
  centeredButtonText: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 14,
    color: "#1e1e1e",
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

/** One labelled row of the money summary. `total` draws the bold last line. */
export function SummaryRow({
  label,
  value,
  total = false,
}: {
  label: string;
  value: string;
  total?: boolean;
}) {
  return (
    <View style={[styles.summaryRow, total && styles.summaryRowTotal]}>
      <Text style={[styles.summaryLabel, total && styles.summaryLabelTotal]}>
        {label}
      </Text>
      <Text style={[styles.summaryValue, total && styles.summaryValueTotal]}>
        {value}
      </Text>
    </View>
  );
}
