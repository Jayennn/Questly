import { useLocalSearchParams } from "expo-router";
import { Component, type ReactNode } from "react";
import { ScrollView, Text } from "react-native";

import HistoryScreen from "./(tabs)/history";
import ExploreScreen from "./(tabs)/explore";
import NotificationsScreen from "./notifications";
import StatementScreen from "./statement";

class Boundary extends Component<
  { children: ReactNode },
  { stack: string | null }
> {
  state = { stack: null as string | null };
  static getDerivedStateFromError(error: Error) {
    return { stack: `${error.message}\n${error.stack ?? ""}` };
  }
  componentDidCatch(error: Error, info: { componentStack?: string | null }) {
    this.setState({ stack: `${error.message}\n\n${info.componentStack ?? ""}` });
  }
  render() {
    if (this.state.stack) {
      return (
        <ScrollView>
          <Text>{this.state.stack.slice(0, 4000)}</Text>
        </ScrollView>
      );
    }
    return this.props.children;
  }
}

const SCREENS = {
  history: HistoryScreen,
  explore: ExploreScreen,
  notifications: NotificationsScreen,
  statement: StatementScreen,
};

export default function DebugCrash() {
  const { name } = useLocalSearchParams<{ name: keyof typeof SCREENS }>();
  const Screen = SCREENS[name] ?? HistoryScreen;
  return (
    <Boundary>
      <Screen />
    </Boundary>
  );
}
