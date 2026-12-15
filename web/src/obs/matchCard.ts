// Data shaping for the OBS match card: which mechanics are shown, how this match compares with the
// player's other matches, and the top death causes. No UI here.
import type { Schemas } from "../api/client";

export type MechanicsRow = Schemas["MechanicsRow"];
export type TagCompare = Schemas["TagCompare"];
type MetricKey = "duelWin" | "ttd" | "crosshair" | "accuracy" | "tts";

export interface CardMetric {
  /** translation key under metric.* */
  key: MetricKey;
  field: "pct_duel_win" | "ttd_med_ms" | "xh_med_deg" | "pct_acc_speed" | "tts_med_ms";
  digits: number;
  lowerIsBetter: boolean;
}

/** Rows of the mechanics table, in reading order (most telling first). */
export const CARD_METRICS: readonly CardMetric[] = [
  { key: "duelWin", field: "pct_duel_win", digits: 0, lowerIsBetter: false },
  { key: "ttd", field: "ttd_med_ms", digits: 0, lowerIsBetter: true },
  { key: "crosshair", field: "xh_med_deg", digits: 1, lowerIsBetter: true },
  { key: "accuracy", field: "pct_acc_speed", digits: 0, lowerIsBetter: false },
  { key: "tts", field: "tts_med_ms", digits: 0, lowerIsBetter: true },
];

/** The comparison columns of the card. */
export const CARD_COLUMNS = ["this_match", "other_matches", "donk_faceit", "donk_faceit_map"] as const;
export type CardColumn = (typeof CARD_COLUMNS)[number];

/** "nuke" / "de_nuke" -> "Nuke". */
export function mapName(map: string): string {
  const m = map.replace(/^(de|cs|ar)_/i, "");
  return m ? m.charAt(0).toUpperCase() + m.slice(1) : map;
}

/** Round half to even at `digits` decimals, like Python's round() and the page's number format (62.5 -> 62). */
export function roundHalfEven(v: number, digits: number): number {
  const m = 10 ** digits;
  const x = v * m;
  const r = Math.round(x);
  const tie = Math.abs(x - Math.trunc(x)) === 0.5;
  return (tie && r % 2 !== 0 ? r - 1 : r) / m;
}

export type Verdict = "better" | "worse" | "same";

/**
 * This match against the player's usual, as displayed: both values rounded the way they are shown,
 * so two equal-looking numbers are never called better or worse. null when either is missing.
 */
export function verdict(
  value: number | null | undefined,
  usual: number | null | undefined,
  m: Pick<CardMetric, "digits" | "lowerIsBetter">,
): Verdict | null {
  if (value == null || usual == null || !Number.isFinite(value) || !Number.isFinite(usual)) return null;
  const a = roundHalfEven(value, m.digits);
  const b = roundHalfEven(usual, m.digits);
  if (a === b) return "same";
  return a < b === m.lowerIsBetter ? "better" : "worse";
}

/** The mechanics rows by comparison column (missing rows are undefined). */
export function mechanicsByColumn(rows: MechanicsRow[]): Partial<Record<CardColumn, MechanicsRow>> {
  const out: Partial<Record<CardColumn, MechanicsRow>> = {};
  for (const r of rows) if ((CARD_COLUMNS as readonly string[]).includes(r.row)) out[r.row as CardColumn] = r;
  return out;
}

/**
 * The most frequent death causes of this match: tags with at least one death, most first (ties: the
 * tag the player usually has less, i.e. the more unusual one, first). not_traded is left out, as in
 * the match list's top tag: it is around 70% for every group, donk included, so a weak sign.
 */
export function topDeathCauses(tags: TagCompare[], n = 3): TagCompare[] {
  return tags
    .filter((t) => t.tag !== "not_traded" && t.n_this > 0)
    .toSorted((a, b) => b.n_this - a.n_this || (a.pct_other_matches ?? 0) - (b.pct_other_matches ?? 0))
    .slice(0, n);
}

/** K/D ratio; with no deaths the kills themselves (as scoreboards do); null without data. */
export function kdRatio(kills: number | null | undefined, deaths: number | null | undefined): number | null {
  if (kills == null || deaths == null) return null;
  return deaths > 0 ? kills / deaths : kills;
}
