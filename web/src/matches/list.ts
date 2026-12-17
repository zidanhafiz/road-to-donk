/**
 * Search, filters, sorting and pages of the match list. All in the browser: the API sends every match
 * (a few hundred rows is small), and the state lives in the URL, so going back from a match review
 * returns to the same view.
 */
import type { Schemas } from "../api/client";

export type Row = Schemas["MatchRow"];

export const RESULTS = ["win", "loss", "draw"] as const;
export const PERIODS = ["7", "30", "90"] as const; // last N days
export const DATE_STATES = ["estimate", "known"] as const; // date still estimated / entered or from FACEIT
export const SORT_KEYS = ["no", "date", "map", "score", "result", "kd", "duels", "duelWin", "crosshair", "ttd", "accuracy", "topTag"] as const;
export const PAGE_SIZE = 25;

export type ResultFilter = (typeof RESULTS)[number];
export type Period = (typeof PERIODS)[number];
export type DateState = (typeof DATE_STATES)[number];
export type SortKey = (typeof SORT_KEYS)[number];
export type Dir = "asc" | "desc";

export interface MatchFilters {
  q?: string;
  map?: string;
  result?: ResultFilter;
  period?: Period;
  date?: DateState;
}
export interface Sort {
  key: SortKey;
  dir: Dir;
}
export interface ListState {
  filters: MatchFilters;
  sort: Sort;
  page: number;
}

export const DEFAULT_SORT: Sort = { key: "no", dir: "desc" }; // newest first
/** Text columns start A to Z; number columns start with the highest. */
export const firstDir = (key: SortKey): Dir => (key === "map" || key === "topTag" ? "asc" : "desc");

const oneOf = <T extends string>(list: readonly T[], v: string | null): T | undefined =>
  v != null && (list as readonly string[]).includes(v) ? (v as T) : undefined;

/** The list state from the URL; unknown values are ignored (a hand-edited or old link still opens). */
export function listFromParams(p: URLSearchParams): ListState {
  const q = p.get("q")?.trim();
  const map = p.get("map")?.trim();
  const key = oneOf(SORT_KEYS, p.get("sort"));
  const dir = oneOf(["asc", "desc"] as const, p.get("dir"));
  const page = Number.parseInt(p.get("page") ?? "", 10);
  const filters: MatchFilters = {};
  if (q) filters.q = q;
  if (map) filters.map = map;
  const result = oneOf(RESULTS, p.get("result"));
  if (result) filters.result = result;
  const period = oneOf(PERIODS, p.get("period"));
  if (period) filters.period = period;
  const date = oneOf(DATE_STATES, p.get("date"));
  if (date) filters.date = date;
  return {
    filters,
    sort: key ? { key, dir: dir ?? firstDir(key) } : DEFAULT_SORT,
    page: Number.isFinite(page) && page > 1 ? page : 1,
  };
}

export type ParamKey = keyof MatchFilters | "sort" | "dir" | "page";

/** The URL query with some values changed (empty removes one). Any change but the page itself goes
 *  back to page 1, so a new filter or sort never opens on an empty page. Other parameters are kept. */
export function withParams(p: URLSearchParams, changes: Partial<Record<ParamKey, string>>): URLSearchParams {
  const next = new URLSearchParams(p);
  for (const [k, v] of Object.entries(changes)) {
    if (v) next.set(k, v);
    else next.delete(k);
  }
  if (!("page" in changes)) next.delete("page");
  return next;
}

/** The URL query without search and filters (sort is kept). */
export function withoutFilters(p: URLSearchParams): URLSearchParams {
  return withParams(p, { q: "", map: "", result: "", period: "", date: "" });
}

export const hasFilters = (f: MatchFilters) => Object.keys(f).length > 0;

const DAY_MS = 86_400_000;

/**
 * The rows that fit every filter. The search matches each word (all must match, case ignored) against
 * the map, match number ("#12" or "12"), demo and FACEIT ids, and the main cause of death (its key and
 * `tagLabel`, the text the page shows).
 */
export function filterRows(rows: Row[], f: MatchFilters, now: Date, tagLabel: (tag: string) => string = (t) => t): Row[] {
  const words = (f.q ?? "").toLowerCase().split(/\s+/).filter(Boolean);
  const since = f.period ? now.getTime() - Number(f.period) * DAY_MS : null;
  return rows.filter((r) => {
    if (f.map && r.map !== f.map) return false;
    if (f.result && r.result !== f.result) return false;
    if (f.date && (f.date === "estimate") !== !r.date_known) return false;
    if (since != null && !(new Date(r.played_at).getTime() >= since)) return false;
    if (!words.length) return true;
    const hay = [r.map, `#${r.match_no}`, r.demo_id, r.faceit_match_id ?? "", r.top_tag ?? "", r.top_tag ? tagLabel(r.top_tag) : ""]
      .join(" ")
      .toLowerCase();
    return words.every((w) => hay.includes(w));
  });
}

const RESULT_RANK: Record<string, number> = { loss: 0, draw: 1, win: 2 };

/** The value a column sorts by; null sorts last in both directions. */
function sortValue(r: Row, key: SortKey, tagLabel: (tag: string) => string): number | string | null {
  switch (key) {
    case "no":
      return r.match_no;
    case "date":
      return new Date(r.played_at).getTime();
    case "map":
      return r.map;
    case "score":
      return r.rounds_won - r.rounds_lost;
    case "result":
      return RESULT_RANK[r.result] ?? null;
    case "kd":
      return r.kills == null || r.deaths == null ? null : r.kills / Math.max(r.deaths, 1);
    case "duels":
      return r.engaged;
    case "duelWin":
      return r.duel_win_pct;
    case "crosshair":
      return r.xh_deg;
    case "ttd":
      return r.ttd_ms;
    case "accuracy":
      return r.acc_pct;
    case "topTag":
      return r.top_tag ? tagLabel(r.top_tag) : null;
  }
}

/** A sorted copy. Missing values go last whichever the direction; ties keep newest first. */
export function sortRows(rows: Row[], sort: Sort, tagLabel: (tag: string) => string = (t) => t): Row[] {
  const sign = sort.dir === "asc" ? 1 : -1;
  return rows
    .map((r) => ({ r, v: sortValue(r, sort.key, tagLabel) }))
    .sort((a, b) => {
      if (a.v == null || b.v == null) {
        if (a.v != null) return -1;
        if (b.v != null) return 1;
      } else if (a.v !== b.v) {
        const c = typeof a.v === "string" ? a.v.localeCompare(String(b.v)) : (a.v as number) - (b.v as number);
        if (c) return c * sign;
      }
      return b.r.match_no - a.r.match_no;
    })
    .map((x) => x.r);
}

export interface Page {
  rows: Row[];
  page: number; // clamped to 1..pages
  pages: number;
  from: number; // 1-based, 0 when empty
  to: number;
}

/** One page of the rows; a page past the end shows the last one. */
export function pageOf(rows: Row[], page: number, size = PAGE_SIZE): Page {
  const pages = Math.max(1, Math.ceil(rows.length / size));
  const p = Math.min(Math.max(1, page), pages);
  const start = (p - 1) * size;
  const slice = rows.slice(start, start + size);
  return { rows: slice, page: p, pages, from: slice.length ? start + 1 : 0, to: start + slice.length };
}
