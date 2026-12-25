import type { Quest } from "./types";

export function showTip(quest: Pick<Quest, "my_role" | "status">) {
  return quest.my_role === "quest_giver" &&
    (quest.status === "completed" || quest.status === "paid");
}

export function tipError(value: string, available: number) {
  if (!/^\d+$/.test(value) || Number(value) < 1 || Number(value) > 999_999_999_999) {
    return "Masukkan nominal rupiah bulat yang valid.";
  }
  return Number(value) > available ? "Saldo kamu tidak mencukupi." : undefined;
}
