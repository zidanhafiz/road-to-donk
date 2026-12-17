import type { Schemas } from "../api/client";
import type { Format } from "../i18n/format";
import { LOCALE } from "../i18n/format";
import { decisionStart } from "../review/referenceModel";

export type Player = "donk" | "jkowi";
export const DEFAULT_PLAYER: Player = "jkowi";
export const isPlayer = (v: string | null | undefined): v is Player => v === "donk" || v === "jkowi";

/** Search params a link to another page keeps: the player (when not the default) and ?lang= (OBS, not saved). */
function carried(player: Player, lang: string | null | undefined): URLSearchParams {
  const q = new URLSearchParams();
  if (player !== DEFAULT_PLAYER) q.set("player", player);
  if (lang) q.set("lang", lang);
  return q;
}

/** Radar replay of one round, starting at `tick`: /replay/<demo>/<round>?t=<tick>[&player=][&lang=] */
export function replayHref(demoId: string, round: number, tick: number, player: Player, lang?: string | null): string {
  const q = new URLSearchParams({ t: String(Math.round(tick)) });
  for (const [k, v] of carried(player, lang)) q.set(k, v);
  return `/replay/${encodeURIComponent(demoId)}/${round}?${q}`;
}

/**
 * Replay of a death's round from a few seconds before its decision point (G9b); with `ex`, reference
 * example ex of that death plays as the ghost, synced at the decision point (?ref=<death tick>&ex=).
 */
export function decisionHref(
  ctx: { demoId: string; player: Player; lang?: string | null; tickRate?: number },
  d: { round: number; death_tick: number },
  decisionTick: number,
  ex?: number,
): string {
  const href = replayHref(ctx.demoId, d.round, decisionStart(decisionTick, ctx.tickRate ?? 64), ctx.player, ctx.lang);
  return ex == null ? href : `${href}&ref=${d.death_tick}&ex=${ex}`;
}

/** This page for another match, keeping the player and ?lang=. */
export function matchHref(demoId: string, player: Player, lang?: string | null): string {
  const q = carried(player, lang).toString();
  return `/match/${encodeURIComponent(demoId)}${q ? `?${q}` : ""}`;
}

/** "name (weapon, HS)", or "(weapon)" when there is no killer (world, bomb). Plain text, never markup. */
export function killerText(killer: string | null | undefined, weapon: string | null | undefined, headshot: boolean | null | undefined): string {
  const inner = `${weapon ?? "?"}${headshot ? ", HS" : ""}`;
  return killer ? `${killer} (${inner})` : `(${inner})`;
}

/** An ISO date-time ("2026-12-15T07:49:11+00:00") as a local date and time in the UI language. */
export function dateTime(iso: string, fmt: Format): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat(LOCALE[fmt.lang], { dateStyle: "medium", timeStyle: "short" }).format(d);
}

/** The label of one tag of one death, if the user gave one. */
export const findLabel = (labels: readonly Schemas["DeathTagLabel"][] | undefined, d: Schemas["Death"], tag: string) =>
  labels?.find((l) => l.round_num === d.round && l.death_tick === d.death_tick && l.tag === tag);

/** How many tags of these deaths carry a label: done / total. */
export function labelProgress(deaths: readonly Schemas["Death"][], labels: readonly Schemas["DeathTagLabel"][] | undefined) {
  let total = 0;
  let done = 0;
  for (const d of deaths) {
    for (const tag of d.tags) {
      total += 1;
      if (findLabel(labels, d, tag)) done += 1;
    }
  }
  return { done, total };
}

/** Anchor of a death card (by cost_rank), so a summary tile can point at it. */
export const deathAnchor = (costRank: number) => `death-${costRank}`;

/** The match detail has no references yet (not built, or out of date since an ingest): the page fetches
 * GET /api/references, which builds them, and fills the death cards when it arrives. */
export const referencesPending = (state: Schemas["MatchDetail"]["references_state"]) => state === "missing" || state === "stale";

/** Deaths with their short pro reference taken from GET /api/references cases (same round and death tick);
 * a death that already has one keeps it. */
export function withReferences(deaths: readonly Schemas["Death"][], cases: readonly Schemas["RefCase"][] | undefined): Schemas["Death"][] {
  if (!cases) return [...deaths];
  const short = new Map(cases.map((c) => [`${c.round}|${c.death_tick}`, c.short]));
  return deaths.map((d) => (d.reference ? d : { ...d, reference: short.get(`${d.round}|${d.death_tick}`) ?? null }));
}

/** Win probability is shown rounded to this many percentage points (config.WP_DISPLAY_STEP, plan G2). */
export const WP_STEP = 5;

/** A win probability (0-1) as whole percent rounded to WP_STEP, halves up (death_cost.pct_step). */
export const wpPct = (p: number | null | undefined): number | null => (p == null ? null : Math.floor((p * 100) / WP_STEP + 0.5) * WP_STEP);

