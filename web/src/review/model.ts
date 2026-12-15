// Game Review logic without UI (Phase 7 G10): eval bar geometry, moment lookup, label styles, URL options.
import type { Schemas } from "../api/client";
import type { FogMode } from "../replay/fog";

export type { FogMode };

export type RoundReview = Schemas["RoundReview"];
export type Moment = Schemas["ReviewMoment"];
export type EvalStep = Schemas["EvalStep"];
export type MomentLabel = Moment["label"];

/** Win probability shown in steps of this many percentage points (config.WP_DISPLAY_STEP, plan G2). */
export const DISPLAY_STEP = 5;

/** 0-1 win probability -> whole percent rounded to DISPLAY_STEP (0.537 -> 55). */
export function displayPct(wp: number): number {
  return Math.round((wp * 100) / DISPLAY_STEP) * DISPLAY_STEP;
}

/** Index of the step in force at `tick` (the last one at or before it; the first before the first). */
export function stepIndex(steps: EvalStep[], tick: number): number {
  let i = 0;
  while (i + 1 < steps.length && steps[i + 1].tick <= tick) i++;
  return i;
}

/** Horizontal position of a tick on the round timeline, 0-100 %. */
export function leftPct(tick: number, t0: number, t1: number): number {
  const span = Math.max(1, t1 - t0);
  return Math.max(0, Math.min(100, (100 * (tick - t0)) / span));
}

/**
 * SVG path of the step line in a 0-100 (x, %) by 0-100 (y, 100 = 0 % win chance) box: each value
 * holds until the next step and the last one until the round's end (t1). Values are display-rounded.
 */
export function stepPath(steps: EvalStep[], t0: number, t1: number): string {
  if (!steps.length) return "";
  const y = (wp: number) => 100 - displayPct(wp);
  const parts: string[] = [];
  steps.forEach((s, i) => {
    const x = leftPct(s.tick, t0, t1);
    parts.push(i === 0 ? `M${x} ${y(s.wp)}` : `H${x} V${y(s.wp)}`);
  });
  parts.push("H100");
  return parts.join(" ");
}

/** Closed area between the step line and the 50 % line (filled ahead above it, behind below it). */
export function stepArea(steps: EvalStep[], t0: number, t1: number): string {
  const line = stepPath(steps, t0, t1);
  if (!line) return "";
  return `${line} V50 H${leftPct(steps[0].tick, t0, t1)} Z`;
}

/** Seconds since freeze end as m:ss (null -> "–"). */
export function mmss(sec: number | null | undefined): string {
  if (sec == null || !Number.isFinite(sec)) return "–";
  const v = Math.max(0, Math.floor(sec));
  return `${Math.floor(v / 60)}:${String(v % 60).padStart(2, "0")}`;
}

/** Steps worth a marker on the bar: kills, the plant, the round end (freeze end is the bar's start). */
export const markedSteps = (steps: EvalStep[]) => steps.filter((s) => s.event !== "freeze_end");

/**
 * Seconds before a moment (its first sight of the enemy) that the replay jumps to, so the lead-up is
 * visible. One value for every jump in the replay: moments panel, eval bar marks, timeline markers
 * (engine.jumpBefore) and coaching mode. (demo_gototick in the game rewinds REWIND_SECONDS = 5 s: the
 * game needs the extra time to settle after a seek.)
 */
export const JUMP_BEFORE_S = 3;

/** Tick a moment click jumps to: a few seconds before first sight of the enemy (or the moment itself). */
export function momentJump(m: Moment, t0: number, tickRate: number): number {
  return Math.max(t0, (m.first_seen_tick ?? m.tick) - JUMP_BEFORE_S * tickRate);
}

/** Lines of a moment's text shown in full in the moments panel; with more, its first line until expanded. */
export const PANEL_FULL_MAX = 2;

/**
 * The G7 sentences of a moment for the moments panel, the most specific first: the headline and the
 * verdict are left out while other sentences follow them (the panel row already shows what happened,
 * the win chance and the label); the coaching card shows them all.
 */
export function panelLines(m: Moment): Moment["text"] {
  let lines = m.text;
  for (const prefix of ["moment.", "verdict."]) {
    if (lines.length > 1 && lines[0].key.startsWith(prefix)) lines = lines.slice(1);
  }
  return lines;
}

/** Seconds a moment stays highlighted after its tick. */
export const ACTIVE_AFTER_S = 2;

/**
 * The moment being watched at `tick`, among those whose window (from its jump point to ACTIVE_AFTER_S
 * after it) holds the tick: the next one still to come, else the latest one that happened. null
 * between moments.
 */
export function activeMoment(moments: Moment[], tick: number, t0: number, tickRate: number): number | null {
  let next: Moment | null = null;
  let past: Moment | null = null;
  for (const m of moments) {
    if (tick < momentJump(m, t0, tickRate) || tick > m.tick + ACTIVE_AFTER_S * tickRate) continue;
    if (m.tick >= tick) {
      if (!next || m.tick < next.tick) next = m;
    } else if (!past || m.tick > past.tick) past = m;
  }
  return (next ?? past)?.idx ?? null;
}

/** Look of each label: a chess-style glyph and a color token; the label's name is always shown too. */
export const LABEL_STYLE: Record<MomentLabel, { glyph: string; color: string }> = {
  great: { glyph: "!", color: "var(--c-review-great)" },
  good: { glyph: "✓", color: "var(--c-good)" },
  inaccuracy: { glyph: "?!", color: "var(--c-warn)" },
  mistake: { glyph: "?", color: "var(--c-review-mistake)" },
  blunder: { glyph: "??", color: "var(--c-critical)" },
  neutral: { glyph: "–", color: "var(--ink-3)" },
};

/** Labels that count against the player, worst first (round picker badge). */
export const BAD_LABELS: MomentLabel[] = ["blunder", "mistake"];

/** Signed whole-percent change between two display-rounded values ("+25", "−30", "0"). */
export function deltaText(before: number, after: number): string {
  const d = displayPct(after) - displayPct(before);
  return d > 0 ? `+${d}` : d < 0 ? `−${-d}` : "0";
}

/** Review options in the URL (?eval=0, ?moments=0, ?fog=reality, ?card=0, ?coach=1): defaults are eval on,
 * moments on, the player's view (hindsight only when asked for), the round card shown at each round's
 * start, coaching mode off. */
export interface ReviewOptions {
  evalBar: boolean;
  moments: boolean;
  fog: FogMode;
  /** open the round card when a round starts (the toolbar opens it either way) */
  roundCard: boolean;
  /** coaching mode: slow down and stop at the moments worth a look */
  coach: boolean;
}

export function parseReviewOptions(search: URLSearchParams): ReviewOptions {
  return {
    evalBar: search.get("eval") !== "0",
    moments: search.get("moments") !== "0",
    fog: search.get("fog") === "reality" ? "reality" : "view",
    roundCard: search.get("card") !== "0",
    coach: search.get("coach") === "1",
  };
}

/** URL params of the review options: kept when the page moves to another round or match. */
export const REVIEW_PARAMS = ["eval", "moments", "fog", "card", "coach", "preaim"] as const;

/** The search string with some review options changed; defaults are left out, other params are kept. */
export function withReviewOptions(search: URLSearchParams, patch: Partial<ReviewOptions>): URLSearchParams {
  const o = { ...parseReviewOptions(search), ...patch };
  const q = new URLSearchParams(search);
  const set = (k: string, v: string | null) => (v == null ? q.delete(k) : q.set(k, v));
  set("eval", o.evalBar ? null : "0");
  set("moments", o.moments ? null : "0");
  set("fog", o.fog === "reality" ? "reality" : null);
  set("card", o.roundCard ? null : "0");
  set("coach", o.coach ? "1" : null);
  return q;
}
