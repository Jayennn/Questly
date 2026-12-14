import { FlatList, Text, View } from "react-native";
import { useLocalSearchParams } from "expo-router";

export default function DebugList() {
  const { mode } = useLocalSearchParams<{ mode?: string }>();
  const data = ["a", "b"];
  return (
    <View style={{ flex: 1, paddingTop: 40 }}>
      <FlatList
        data={data}
        keyExtractor={(item) => item}
        {...(mode === "cls" ? { contentContainerClassName: "gap-2 px-5" } : {})}
        {...(mode === "style" ? { contentContainerStyle: { gap: 8 } } : {})}
        renderItem={({ item }) => <Text>{item}</Text>}
      />
    </View>
  );
}
