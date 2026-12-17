// Data shaping for the Progress page (and its OBS view): per-match series and the Elo history.
import type { Schemas } from "../api/client";
import type { MetricPoint } from "../components/charts/MetricLine";
import type { Format } from "../i18n/format";
import { LOCALE } from "../i18n/format";

export type ProgressRow = Schemas["ProgressRow"];
export type DonkReference = Schemas["DonkReference"];
export type EloSnapshot = Schemas["EloPoint"];

/** The per-match metrics of the Progress page, in the order of the Streamlit page. */
export const PROGRESS_METRICS = [
  { id: "ttd", column: "ttd_ms" },
  { id: "accuracy", column: "acc_pct" },
  { id: "crosshair", column: "xh_deg" },
  { id: "duelWin", column: "duel_win_pct" },
  { id: "kd", column: "kd" },
] as const;

export type ProgressMetric = (typeof PROGRESS_METRICS)[number];
export type ProgressMetricId = ProgressMetric["id"];

export function progressMetric(id: string | null | undefined): ProgressMetric {
  return PROGRESS_METRICS.find((m) => m.id === id) ?? PROGRESS_METRICS[0];
}

/** Formats one value of a progress metric (also used for donk's reference line). */
export function metricValue(fmt: Format, id: ProgressMetricId | "tag", v: number): string {
  switch (id) {
    case "ttd":
      return fmt.ms(v);
    case "accuracy":
    case "duelWin":
    case "tag":
      return fmt.percent(v);
    case "crosshair":
      return `${fmt.number(v, 1)}°`;
    case "kd":
      return fmt.number(v, 2);
  }
}

/** "#4 · ~Dec 15, 2026 · dust2 · 13-5": the tooltip heading of one match ("~" = estimated date). */
export function matchLabel(fmt: Format, r: ProgressRow): string {
  return `#${r.match_no} · ${r.date_known ? "" : "~"}${fmt.date(r.played_at)} · ${r.map} · ${r.rounds_won}-${r.rounds_lost}`;
}

/**
 * One point per match that has a value, in match order. Matches without a value are left out, as on
 * the Streamlit page (drop_nulls), so the x axis only lists matches with a point.
 */
export function seriesPoints(rows: ProgressRow[], value: (r: ProgressRow) => number | null | undefined, fmt: Format): MetricPoint[] {
  return [...rows]
    .sort((a, b) => a.match_no - b.match_no)
    .flatMap((r) => {
      const v = value(r);
      return v == null || !Number.isFinite(v) ? [] : [{ x: r.match_no, label: matchLabel(fmt, r), v }];
    });
}

export const metricPoints = (rows: ProgressRow[], m: ProgressMetric, fmt: Format) => seriesPoints(rows, (r) => r[m.column], fmt);

/** % of the player's deaths by enemies that carry `tag`, per match. */
export const tagPoints = (rows: ProgressRow[], tag: string, fmt: Format) => seriesPoints(rows, (r) => r.death_tag_pct[tag], fmt);

/** Death tags in API order (the order of config.DEATH_TAG_WEIGHTS), from whichever source has them. */
export function deathTags(rows: ProgressRow[], donk: DonkReference | null | undefined): string[] {
  const keys = new Set<string>(Object.keys(donk?.death_tag_pct ?? {}));
  for (const r of rows) for (const k of Object.keys(r.death_tag_pct)) keys.add(k);
  return [...keys];
}

/** The URL value for a death tag, falling back to the first known tag. */
export function pickTag(tags: string[], wanted: string | null | undefined): string | undefined {
  return wanted && tags.includes(wanted) ? wanted : tags[0];
}

export interface EloPoint {
  t: number; // snapshot time, ms since epoch
  at: string; // ISO time as the API sent it
  elo: number;
  level: number | null;
}

/** Elo snapshots with an Elo value, oldest first, with a numeric time for a time axis. */
export function eloPoints(history: EloSnapshot[]): EloPoint[] {
  return history
    .flatMap((e) => {
      const t = Date.parse(e.at);
      return e.elo == null || Number.isNaN(t) ? [] : [{ t, at: e.at, elo: e.elo, level: e.level }];
    })
    .sort((a, b) => a.t - b.t);
}

/** Date and time of a snapshot in the UI language, local time zone (several syncs can fall on one day). */
export function dateTime(fmt: Format, iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? iso
    : new Intl.DateTimeFormat(LOCALE[fmt.lang], { dateStyle: "medium", timeStyle: "short" }).format(d);
}
