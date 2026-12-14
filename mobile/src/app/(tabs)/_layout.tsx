import { colors } from "@/constants/theme";
import { StyledImage } from "@/components/ui/interop";
import { Tabs } from "expo-router";
import { Platform } from "react-native";

/**
 * The tab bar.
 *
 * Icons are PNGs rather than an icon font because they are the ones drawn for
 * this app: the globe is the Guild (`explore`), the clipboard is History. The
 * unfocused state is `opacity-45`.
 *
 * `tabBarStyle` stays a style object: it configures the navigator, which renders
 * the bar itself, so there is no element for a className to reach.
 *
 * The icons are `StyledImage`, not `expo-image`'s `Image`: only React Native's own
 * components are rewritten by the CSS interop, so a bare `Image` would receive a
 * `className` it does not read and render at zero size.
 */
export default function TabsLayout() {
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarShowLabel: false,
        tabBarStyle: {
          backgroundColor: colors.background,
          borderTopColor: colors.border,
          borderTopWidth: 1,
          height: Platform.OS === "ios" ? 88 : 72,
          paddingTop: 10,
          paddingBottom: Platform.OS === "ios" ? 28 : 12,
          elevation: 4,
          shadowColor: colors.textPrimary,
          shadowOffset: { width: 0, height: -2 },
          shadowOpacity: 0.05,
          shadowRadius: 4,
        },
      }}
    >
      <Tabs.Screen
        name="index"
        options={{
          title: "Home",
          tabBarIcon: ({ focused }) => (
            <StyledImage
              source={require("@/assets/images/tabIcons/tab-home.png")}
              className={focused ? "h-10.5 w-11" : "h-10.5 w-11 opacity-45"}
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
            <StyledImage
              source={require("@/assets/images/tabIcons/tab-inventory.png")}
              className={focused ? "h-10.5 w-11" : "h-10.5 w-11 opacity-45"}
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
            <StyledImage
              source={require("@/assets/images/tabIcons/tab-quests.png")}
              className={focused ? "h-10.5 w-11" : "h-10.5 w-11 opacity-45"}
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
            <StyledImage
              source={require("@/assets/images/tabIcons/tab-profile.png")}
              className={focused ? "h-10.5 w-11" : "h-10.5 w-11 opacity-45"}
              contentFit="contain"
            />
          ),
        }}
      />
    </Tabs>
  );
}
