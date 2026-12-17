/** Tabs of the Review match page (Phase 9) and of its Mechanics tab, kept in the URL (?tab=&view=). */
export const MATCH_TABS = ["overview", "ai", "mechanics", "deaths"] as const;
export type MatchTab = (typeof MATCH_TABS)[number];

export const MECH_VIEWS = ["general", "aim", "utility", "trades", "clutches"] as const;
export type MechView = (typeof MECH_VIEWS)[number];

/** The tab named in ?tab=, Overview when it is missing or unknown. */
export function matchTab(params: URLSearchParams): MatchTab {
  const v = params.get("tab");
  return MATCH_TABS.find((x) => x === v) ?? "overview";
}

/** The Mechanics view named in ?view=, General when it is missing or unknown. */
export function mechView(params: URLSearchParams): MechView {
  const v = params.get("view");
  return MECH_VIEWS.find((x) => x === v) ?? "general";
}

/** The query string for a tab (and Mechanics view), keeping the other parameters (?player=, ?lang=). */
export function tabSearch(search: string | URLSearchParams, tab: MatchTab, view?: MechView): string {
  const p = new URLSearchParams(search);
  p.set("tab", tab);
  if (view) p.set("view", view);
  return `?${p}`;
}
