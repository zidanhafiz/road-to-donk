// Coaching mode of the radar replay (Phase 7 G10, part 2) without UI: which moments playback stops at,
// where it slows down, and moving between those stops. All its settings are in this one block.
import { type Moment, type MomentLabel, momentJump } from "./model";

// --- Phase 7 G10b: coaching mode ----------------------------------------------------------------
/** Labels playback stops at (evaluated moments only; grenades and rounds without contact are never judged). */
export const COACH_STOP_LABELS: readonly MomentLabel[] = ["inaccuracy", "mistake", "blunder", "great"];
/** Playback speed (1 = real time) in the lead-up to a stop; a slower speed picked by the user is kept. */
export const COACH_SLOW_SPEED = 0.5;
/** The lead-up starts this many seconds before first sight of the enemy (or the moment, when earlier). */
export const COACH_SLOW_BEFORE_S = 1.5;
// Jump target of "next" / "previous": momentJump (model.ts, JUMP_BEFORE_S before first sight), the
// same point a click in the moments panel or on an eval bar mark jumps to.

/** A moment playback stops at: its index in the round's moments, the tick it pauses on, where it slows down. */
export interface CoachStop {
  idx: number;
  tick: number;
  /** first tick of the slow lead-up */
  slowFrom: number;
  /** where "next" / "previous" jump to (momentJump) */
  jump: number;
}

/** The moments worth stopping at, in time order (ties: moment order). */
export function coachStops(
  moments: Moment[],
  t0: number,
  tickRate: number,
  labels: readonly MomentLabel[] = COACH_STOP_LABELS,
): CoachStop[] {
  return moments
    .filter((m) => m.evaluated && labels.includes(m.label))
    .map((m) => ({
      idx: m.idx,
      tick: m.tick,
      slowFrom: Math.max(t0, Math.min(m.first_seen_tick ?? m.tick, m.tick) - COACH_SLOW_BEFORE_S * tickRate),
      jump: momentJump(m, t0, tickRate),
    }))
    .sort((a, b) => a.tick - b.tick || a.idx - b.idx);
}

/**
 * The stop playback passes when it moves from `from` to `to` in one animation frame (from < stop <= to),
 * the earliest when several; null when none. A stop at `from` itself (paused on it, then continued) is
 * not passed again, and a seek never stops anywhere: only frames of playback are checked.
 */
export function passedStop(stops: CoachStop[], from: number, to: number): CoachStop | null {
  for (const s of stops) if (s.tick > from && s.tick <= to) return s;
  return null;
}

/** Playback speed at `tick`: slowed to COACH_SLOW_SPEED in the lead-up of a stop [slowFrom, tick). */
export function coachSpeed(stops: CoachStop[], tick: number, speed: number): number {
  const slow = stops.some((s) => tick >= s.slowFrom && tick < s.tick);
  return slow ? Math.min(speed, COACH_SLOW_SPEED) : speed;
}

/**
 * Stop index "next moment" goes to. `at` = index (in `stops`) of the stop playback is at: paused on it,
 * jumped to it, or played on from it; null after a manual seek, then the first stop still to come.
 */
export function nextStop(stops: CoachStop[], tick: number, at: number | null): number | null {
  const i = at != null ? at + 1 : stops.findIndex((s) => s.tick > tick);
  return i >= 0 && i < stops.length ? i : null;
}

/**
 * Stop index "previous moment" goes to: the one before `at`, or `at` itself once playback has moved
 * past it (watch it again, like "previous" in a music player). Without `at`: the last stop passed.
 */
export function prevStop(stops: CoachStop[], tick: number, at: number | null): number | null {
  if (at != null && at < stops.length) {
    const i = tick > stops[at].tick ? at : at - 1;
    return i >= 0 ? i : null;
  }
  let last: number | null = null;
  stops.forEach((s, i) => {
    if (s.tick < tick) last = i;
  });
  return last;
}
