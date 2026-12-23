import type { BoardView, Snapshot } from "./types";

export type Page = "ranking" | "compare" | "value" | "method";

/** 页面当前停在哪，全部写进网址，所以能分享、能后退 */
export interface Route {
  page: Page;
  view: BoardView;
  /** 打开着详情的模型 */
  model: string | null;
  /** 挑出来要对比的模型 */
  compare: string[];
}

export const MAX_COMPARE = 4;
export const HOME: Route = { page: "ranking", view: "overall", model: null, compare: [] };

/** 网址可能是别人手改的，或者模型已经下榜，认不出来的一律忽略 */
export function readRoute(search: string, snapshot: Snapshot): Route {
  const q = new URLSearchParams(search);
  const known = (id: string) => snapshot.models.some((m) => m.id === id);
  const page = q.get("page") as Page;
  const view = q.get("view") as BoardView;
  const model = q.get("model") ?? "";
  return {
    page: ["compare", "value", "method"].includes(page) ? page : "ranking",
    view: view in snapshot.categories ? view : "overall",
    model: known(model) ? model : null,
    compare: [...new Set(q.get("m")?.split(",").filter(known))].slice(0, MAX_COMPARE),
  };
}

export function routeUrl({ page, view, model, compare }: Route): string {
  const q = new URLSearchParams();
  if (page !== "ranking") q.set("page", page);
  if (page === "ranking" && view !== "overall") q.set("view", view);
  if (page === "compare" && compare.length) q.set("m", compare.join(","));
  if (model) q.set("model", model);
  const search = q.toString().replaceAll("%2C", ",");
  return search ? `?${search}` : window.location.pathname;
}
