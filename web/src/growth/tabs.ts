export const GROWTH_TABS = ["progress", "vs-donk"] as const;
export type GrowthTab = (typeof GROWTH_TABS)[number];

/** The tab named in ?tab=, Progress when it is missing or unknown. */
export function growthTab(params: URLSearchParams): GrowthTab {
  const v = params.get("tab");
  return GROWTH_TABS.find((x) => x === v) ?? "progress";
}

/** The Growth URL for a tab, keeping the other query parameters (e.g. ?metric= of an old /progress link). */
export function growthUrl(tab: GrowthTab, search: string): string {
  const params = new URLSearchParams(search);
  params.set("tab", tab);
  return `/growth?${params}`;
}
