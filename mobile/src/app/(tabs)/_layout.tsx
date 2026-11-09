import { colors } from "@/constants/theme";
import { Image } from "expo-image";
import { Tabs } from "expo-router";
import { Platform, StyleSheet } from "react-native";

export default function TabsLayout() {
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarShowLabel: false,
        tabBarStyle: styles.tabBar,
        tabBarItemStyle: styles.tabBarItem,
      }}
    >
      <Tabs.Screen
        name="index"
        options={{
          title: "Home",
          tabBarIcon: ({ focused }) => (
            <Image
              source={require("@/assets/images/tabIcons/tab-home.png")}
              style={[styles.tabIcon, !focused && styles.tabIconInactive]}
              contentFit="contain"
            />
          ),
        }}
      />
      <Tabs.Screen
        name="explore"
        options={{
          title: "Explore",
          tabBarIcon: ({ focused }) => (
            <Image
              source={require("@/assets/images/tabIcons/tab-quests.png")}
              style={[styles.tabIcon, !focused && styles.tabIconInactive]}
              contentFit="contain"
            />
          ),
        }}
      />
      <Tabs.Screen
        name="history"
        options={{
          title: "History",
          tabBarIcon: ({ focused }) => (
            <Image
              source={require("@/assets/images/tabIcons/tab-inventory.png")}
              style={[styles.tabIcon, !focused && styles.tabIconInactive]}
              contentFit="contain"
            />
          ),
        }}
      />
      <Tabs.Screen
        name="profile"
        options={{
          title: "Profile",
          tabBarIcon: ({ focused }) => (
            <Image
              source={require("@/assets/images/tabIcons/tab-profile.png")}
              style={[styles.tabIcon, !focused && styles.tabIconInactive]}
              contentFit="contain"
            />
          ),
        }}
      />
    </Tabs>
  );
}

const styles = StyleSheet.create({
  tabBar: {
    backgroundColor: "#ffffff",
    borderTopWidth: 1,
    borderTopColor: colors.border,
    height: Platform.OS === "ios" ? 88 : 72,
    paddingTop: 10,
    paddingBottom: Platform.OS === "ios" ? 28 : 12,
    elevation: 4,
    shadowColor: "#000000",
    shadowOffset: { width: 0, height: -2 },
    shadowOpacity: 0.05,
    shadowRadius: 4,
  },
  tabBarItem: {
    alignItems: "center",
    justifyContent: "center",
  },
  tabIcon: {
    width: 44,
    height: 42,
  },
  tabIconInactive: {
    opacity: 0.45,
  },
});
