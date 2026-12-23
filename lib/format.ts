import type { Lang } from "./lang-detect";
import type { LedgerRow } from "./types";

/** 价格写到几位：不到 1 美元两位，不到 10 美元一位，再贵取整 */
export function roundPrice(price: number): number {
  return Number(price.toFixed(price < 1 ? 2 : price < 10 ? 1 : 0));
}

export function formatPrice(price: number | null): string {
  if (price === null) return "—";
  const shown = roundPrice(price);
  return `$${shown < 1 ? shown.toFixed(2) : shown}`;
}

export function formatContext(tokens: number | null): string {
  if (!tokens) return "—";
  return tokens >= 1_000_000 ? `${Math.floor(tokens / 100_000) / 10}M` : `${Math.round(tokens / 1000)}K`;
}

/** 每题成本和整轮成本口径不同，单位必须写出来 */
export function formatCost(row: LedgerRow, lang: Lang): string | null {
  if (!row.cost_usd) return null;
  const amount = row.cost_usd >= 100 ? `$${Math.round(row.cost_usd)}` : `$${row.cost_usd.toFixed(2)}`;
  return `${amount} ${row.cost_unit === "per_task" ? (lang === "en" ? "a task" : "每题") : lang === "en" ? "a run" : "整轮"}`;
}

/** 统一按 UTC 算，在哪儿看都是同一天 */
export function formatDay(iso: string, lang: Lang, withYear = false): string {
  return new Date(iso).toLocaleDateString(lang === "en" ? "en-US" : "zh-CN", {
    month: "short",
    day: "numeric",
    year: withYear ? "numeric" : undefined,
    timeZone: "UTC",
  });
}

export function percent(share: number): string {
  return `${Math.round(share * 100)}%`;
}
