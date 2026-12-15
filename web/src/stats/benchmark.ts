// Data shaping for the "Me vs donk" page (and its OBS view): filters in the URL, bars per group.
import type { BenchmarkFilters } from "../api/queries";
import type { Schemas } from "../api/client";

export type GroupMechanics = Schemas["GroupMechanics"];
export type GroupDeathRates = Schemas["GroupDeathRates"];
export type Group = GroupMechanics["group"];

/** Group order on every chart and table: me first, then donk on FACEIT, then donk in tournaments. */
export const GROUPS: readonly Group[] = ["jkowi", "donk FACEIT", "donk pro"];

export const WEAPONS = ["rifle", "sniper", "pistol", "smg", "heavy"] as const;
export const APPEARS = ["crosshair", "edge"] as const;
export type Weapon = (typeof WEAPONS)[number];
export type Appear = (typeof APPEARS)[number];

/** The four mechanics panels, as on the Streamlit page; `metric` is the key in the "metric" locale section. */
export const PANELS = [
  { column: "xh_med_deg", metric: "crosshair", digits: 1 },
  { column: "ttd_med_ms", metric: "ttd", digits: 0 },
  { column: "pct_acc_speed", metric: "accuracy", digits: 0 },
  { column: "pct_duel_win", metric: "duelWin", digits: 0 },
] as const;
export type Panel = (typeof PANELS)[number];

/** Columns of the mechanics table, in the API's order (benchmark.mechanics_aggs). */
export const TABLE_COLUMNS = [
  { column: "engaged", digits: 0 },
  { column: "n_xh", digits: 0 },
  { column: "xh_med_deg", digits: 1 },
  { column: "xh_p75_deg", digits: 1 },
  { column: "pct_xh_lt5", digits: 0 },
  { column: "n_ttd", digits: 0 },
  { column: "ttd_med_ms", digits: 0 },
  { column: "n_tts", digits: 0 },
  { column: "tts_med_ms", digits: 0 },
  { column: "speed_shot_med", digits: 0 },
  { column: "n_acc", digits: 0 },
  { column: "pct_acc_speed", digits: 0 },
  { column: "pct_edge", digits: 0 },
  { column: "pct_duel_win", digits: 0 },
] as const satisfies readonly { column: keyof GroupMechanics; digits: number }[];

const isWeapon = (v: string | null): v is Weapon => (WEAPONS as readonly string[]).includes(v ?? "");
const isAppear = (v: string | null): v is Appear => (APPEARS as readonly string[]).includes(v ?? "");

/** Filters from the URL query (?map=&weapon=&appear=); unknown weapon/appear values are ignored. */
export function filtersFromParams(p: URLSearchParams): BenchmarkFilters {
  const map = p.get("map")?.trim();
  const weapon = p.get("weapon");
  const appear = p.get("appear");
  return {
    ...(map ? { map } : {}),
    ...(isWeapon(weapon) ? { weapon } : {}),
    ...(isAppear(appear) ? { appear } : {}),
  };
}

/**
 * The URL query with one filter changed; other parameters (e.g. ?lang= of an OBS source) are kept.
 * An empty value ("all") removes the filter.
 */
export function withFilter(p: URLSearchParams, key: keyof BenchmarkFilters, value: string): URLSearchParams {
  const next = new URLSearchParams(p);
  if (value) next.set(key, value);
  else next.delete(key);
  return next;
}

export interface GroupBar {
  group: Group;
  v: number | null;
  n: number | null; // sample size behind v (duels, or deaths)
}

const byGroup = <T extends { group: Group }>(rows: T[]): T[] =>
  [...rows].sort((a, b) => GROUPS.indexOf(a.group) - GROUPS.indexOf(b.group));

/** One bar per group for a mechanics panel; n = the group's duels (engaged), as in the Streamlit tooltip. */
export function panelBars(rows: GroupMechanics[], column: Panel["column"]): GroupBar[] {
  return byGroup(rows).map((r) => ({ group: r.group, v: r[column], n: r.engaged }));
}

export interface TagBars {
  tag: string;
  bars: GroupBar[];
}

/** Per death tag, one bar per group (% of deaths by enemies with that tag); n = the group's deaths. */
export function deathTagBars(rows: GroupDeathRates[]): TagBars[] {
  const sorted = byGroup(rows);
  const tags: string[] = [];
  for (const r of sorted) for (const t of Object.keys(r.pct)) if (!tags.includes(t)) tags.push(t);
  return tags.map((tag) => ({ tag, bars: sorted.map((r) => ({ group: r.group, v: r.pct[tag] ?? null, n: r.deaths })) }));
}

/** One x axis maximum for all death-tag charts, so bars compare across tags: the largest share rounded up to 10, at most 100. */
export function sharedMax(data: TagBars[]): number {
  const top = Math.max(0, ...data.flatMap((d) => d.bars.map((b) => b.v ?? 0)));
  return Math.min(100, Math.max(10, Math.ceil(top / 10) * 10));
}
