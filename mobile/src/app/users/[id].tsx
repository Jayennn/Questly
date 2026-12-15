import { router, useLocalSearchParams } from "expo-router";

import { AppHeader, Screen } from "@/components/layout";
import { PublicProfileView } from "@/components/public-profile-view";
import { goBackOrReplace } from "@/lib/navigation";

/**
 * Full-screen public profile route (`/users/[id]`) reached from Quest Detail
 * (tapping the Quest Giver) or anywhere else a public profile is linked.
 */
export default function PublicProfileRoute() {
  const { id } = useLocalSearchParams<{ id: string }>();

  return (
    <Screen
      edges={["top", "bottom"]}
      header={
        <AppHeader
          align="left"
          title="Public Profile"
          onBack={() => goBackOrReplace(router, "/(tabs)/explore")}
          backLabel="Kembali"
        />
      }
    >
      <PublicProfileView userId={id} />
    </Screen>
  );
}
