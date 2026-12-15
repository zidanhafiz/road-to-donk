// Radar replay logic without UI (ported from dashboard/replay_player.html): which sample to show at
// a tick, interpolation between the 16 Hz samples, timeline markers, kill feed, clock.
import type { Schemas } from "../api/client";
import { JUMP_BEFORE_S } from "../review/model";

export type Replay = Schemas["Replay"];
export type ReplayKill = Schemas["ReplayKill"];
export type Ghost = Schemas["ReplayGhost"];
/** One sample: radar px, radar py, yaw (degrees), health, level (0 upper, 1 lower). */
export type Pos = [number, number, number, number, number];
export interface Track {
  pos: (number[] | null)[];
}

/** Radar images are 1024 px; a two-level map shows the lower level to the right. */
export const RADAR = 1024;

/** Ticks between two samples (4 = 16 Hz at 64 tick). */
export function frameStep(frames: number[]): number {
  return frames.length > 1 ? frames[1] - frames[0] : 4;
}

/** Index of the last sample with tick <= t (binary search); 0 before the first sample. */
export function frameIndex(t: number, frames: number[]): number {
  let lo = 0;
  let hi = frames.length - 1;
  if (hi < 0 || t <= frames[0]) return 0;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (frames[mid] <= t) lo = mid;
    else hi = mid - 1;
  }
  return lo;
}

/** Angle between a and b (degrees), the short way round: 350° -> 10° passes 0°, not 180°. */
export function lerpAngle(a: number, b: number, f: number): number {
  const d = ((((b - a + 540) % 360) + 360) % 360) - 180;
  return a + d * f;
}

/**
 * Position of a track at tick t, interpolated between samples. A dead or missing sample gives null.
 * No interpolation across a level change (the dot jumps between the two radars).
 * bounded: null outside the track's time range (the ghost); players stay at their last sample.
 */
export function posAt(track: Track, t: number, frames: number[], step: number, bounded = false): Pos | null {
  if (bounded && (frames.length === 0 || t < frames[0] || t > frames[frames.length - 1] + step)) return null;
  const i = frameIndex(t, frames);
  const a = track.pos[i] as Pos | null | undefined;
  if (!a) return null;
  const b = track.pos[i + 1] as Pos | null | undefined;
  if (!b || b[4] !== a[4]) return a;
  const f = Math.min(1, Math.max(0, (t - frames[i]) / step));
  return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, lerpAngle(a[2], b[2], f), a[3], a[4]];
}

/** x on the canvas: the lower level is drawn to the right of the upper one. */
export const xOf = (px: number, lvl: number) => px + (lvl ? RADAR : 0);

export const clampTick = (P: Replay, t: number) => Math.max(P.t0, Math.min(P.t1, t));

/** Where a marker click jumps: JUMP_BEFORE_S before the event, so the lead-up is visible. */
export const jumpBefore = (P: Replay, tick: number) => Math.max(P.t0, tick - JUMP_BEFORE_S * P.tick_rate);

export const targetSid = (P: Replay) => P.players.find((p) => p.target)?.sid;

export type MarkKind = "death" | "kill" | "other" | "sync";
export interface Mark {
  tick: number;
  kind: MarkKind;
  /** position on the timeline, 0-100 % */
  left: number;
  kill?: ReplayKill;
  /** death-cause tags when the target died at this tick */
  tags?: string[];
}

/** Timeline markers: target deaths, target kills, other kills, and the ghost's sync point. */
export function timelineMarks(P: Replay): Mark[] {
  const span = Math.max(1, P.t1 - P.t0);
  const me = targetSid(P);
  const left = (tick: number) => (100 * (tick - P.t0)) / span;
  const marks: Mark[] = P.kills.map((k) => ({
    tick: k.tick,
    kind: k.vs === me ? "death" : k.as === me ? "kill" : "other",
    left: left(k.tick),
    kill: k,
    tags: P.target_deaths.find((d) => d.tick === k.tick)?.tags,
  }));
  if (P.ghost) marks.push({ tick: P.ghost.seen, kind: "sync", left: left(P.ghost.seen) });
  return marks;
}

/** Kill feed: the last 5 kills of the past 8 seconds. */
export function killFeed(P: Replay, cur: number): ReplayKill[] {
  return P.kills.filter((k) => k.tick <= cur && cur - k.tick < 8 * P.tick_rate).slice(-5);
}

/** Round clock since freeze time ended, m:ss; ended = past the round's end (the after-round). */
export function clock(P: Replay, cur: number): { text: string; ended: boolean } {
  const s = Math.max(0, (cur - P.t0) / P.tick_rate);
  return { text: `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`, ended: cur > P.round_end };
}

/** Radar image of a map, served (and cached by the browser) by the API. */
export const radarUrl = (map: string, lower: boolean) =>
  `/api/maps/${encodeURIComponent(map)}/radar.png${lower ? "?lower=true" : ""}`;

/** Shots are drawn for 6 ticks after they are fired. */
export const SHOT_TICKS = 6;
