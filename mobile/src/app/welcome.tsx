import { Button } from "@/components/ui/button";
import { Heading } from "@/components/ui/heading";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { StyledImage } from "@/components/ui/interop";
import { router } from "expo-router";
import { View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

export default function Index() {
  return (
    <SafeAreaView className="flex-1 bg-background">
      <View className="flex-1 justify-between px-6 pt-12 pb-6">
        {/* Decorative / Hero Graphic */}
        <View className="flex-1 items-center justify-center">
          <StyledImage
            source={require("@/assets/images/questly.png")}
            className="mb-5 h-35 w-35"
            contentFit="contain"
          />
          <Heading
            size="5xl"
            bold
            className="text-center tracking-tight text-foreground"
          >
            Questly
          </Heading>
          <Text size="md" bold className="mt-1 mb-2 text-center text-foreground">
            Kamu malas? Jadikan misi aja!
          </Text>
        </View>

        {/* Action Button Section */}
        <VStack space="md" className="w-full">
          <Button text="Log In" onPress={() => router.push("/login")} />
          <Button
            variant="outline"
            text="Create Account"
            onPress={() => router.push("/register")}
          />
        </VStack>
      </View>
    </SafeAreaView>
  );
}
