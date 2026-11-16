import { QuestDetailSheet } from "@/components/quest-detail-sheet";
import { router, useLocalSearchParams } from "expo-router";
import { StyleSheet, View } from "react-native";

/**
 * The quest drawer, reached by opening `/quest/<id>`.
 *
 * The route exists so a quest can be linked to and reopened after a reload; the
 * presentation is `transparentModal` so the screen underneath — the map, or the
 * quest board — stays visible behind the scrim, which is the whole point of a
 * drawer. Dismissing the sheet pops the route, so the URL never claims a sheet
 * is open when it is not.
 *
 * ## Two modal layers, not verified on a device
 *
 * `@expo/ui`'s community `BottomSheet` is itself a modal presentation: a SwiftUI
 * sheet on iOS, a Material3 `ModalBottomSheet` on Android, and an inline dialog on
 * web. This route wraps it in a second one. On web the outer layer is what makes
 * it an overlay, so the pair is intentional there; on iOS and Android it means
 * two scrims and two dismissal paths, and `onClose` pops the route while the
 * native sheet is still animating out.
 *
 * The failure modes that would show up are a flash of the previous screen during
 * dismissal, a scrim that stays after the sheet is gone, or a back gesture that
 * closes both layers at once. **None of them has been observed, because this was
 * written and reviewed without a simulator or device.** Do not record this as
 * fixed until someone runs it on iOS and Android and watches the dismissal.
 */
export default function QuestDetailRoute() {
  const { id } = useLocalSearchParams<{ id: string }>();

  const close = () => {
    // A deep link into this route has nothing behind it, so falling back to the
    // quest board beats a `back()` that silently does nothing.
    if (router.canGoBack()) {
      router.back();
    } else {
      router.replace("/explore");
    }
  };

  return (
    <View style={styles.container}>
      <QuestDetailSheet questId={id} onClose={close} />
    </View>
  );
}

const styles = StyleSheet.create({
  // Transparent, so the previous screen shows through between the sheet and the
  // status bar. The sheet draws its own scrim.
  container: {
    flex: 1,
    backgroundColor: "transparent",
  },
});
