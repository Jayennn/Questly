import { Box } from "@/components/ui/box";
import { StyledImage } from "@/components/ui/interop";
import { Text } from "@/components/ui/text";
import { colors } from "@/constants/theme";
import { unreadBadgeLabel } from "@/lib/notifications";
import { useActionRequired } from "@/lib/use-action-required";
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
  const { totalCount } = useActionRequired();
  const actionBadge = unreadBadgeLabel(totalCount);

  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarShowLabel: false,
        tabBarStyle: {
          backgroundColor: colors.background,
          // A hairline and nothing else. The bar used to carry `elevation: 4`
          // plus a shadow, which read as a floating slab under a flat white
          // screen; every other surface in the app separates itself with a
          // `border-border` line, so the bar does too.
          borderTopColor: colors.border,
          borderTopWidth: 1,
          height: Platform.OS === "ios" ? 88 : 72,
          paddingTop: 10,
          paddingBottom: Platform.OS === "ios" ? 28 : 12,
          elevation: 0,
          shadowOpacity: 0,
        },
        // The keyboard already covers the bar on a form screen; leaving it up
        // puts a row of dead taps under the thumb.
        tabBarHideOnKeyboard: true,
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
            <Box className="relative h-10.5 w-11 items-center justify-center">
              <StyledImage
                source={require("@/assets/images/tabIcons/tab-quests.png")}
                className={focused ? "h-10.5 w-11" : "h-10.5 w-11 opacity-45"}
                contentFit="contain"
              />
              {actionBadge ? (
                <Box
                  className="absolute -top-0.5 -right-1 min-w-[18px] items-center justify-center rounded-full border-2 border-background bg-destructive px-1 py-px"
                  accessibilityLabel={`${totalCount} tugas perlu tindakan`}
                >
                  <Text size="2xs" bold className="text-[10px] leading-tight text-primary-foreground">
                    {actionBadge}
                  </Text>
                </Box>
              ) : null}
            </Box>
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
