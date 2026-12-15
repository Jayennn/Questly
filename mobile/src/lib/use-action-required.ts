import { useMemo } from "react";

import {
  selectActionRequired,
  type ActionRequiredSummary,
} from "./actionRequired";
import { useQuestHistory } from "./queries";

/**
 * Live unified "Perlu Tindakan" summary across both roles (`mine` = Quest Giver,
 * `assigned` = Adventurer), derived directly from TanStack Query's cached
 * history pages with zero extra backend endpoints.
 */
export function useActionRequired(): ActionRequiredSummary {
  const mine = useQuestHistory("mine");
  const assigned = useQuestHistory("assigned");

  const publishedQuests = useMemo(
    () => mine.data?.pages.flatMap((page) => page.results) ?? [],
    [mine.data],
  );
  const assignedQuests = useMemo(
    () => assigned.data?.pages.flatMap((page) => page.results) ?? [],
    [assigned.data],
  );

  return useMemo(
    () => selectActionRequired(publishedQuests, assignedQuests),
    [assignedQuests, publishedQuests],
  );
}
