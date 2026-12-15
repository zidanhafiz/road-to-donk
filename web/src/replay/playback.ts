// Playback clock without UI: the clip of a round that plays, stepping it per animation frame, looping.
// Used by the controls-free radar (OBS views); the /replay page keeps its own player.

/** Longest step of one animation frame: after a hidden tab (or OBS scene) the replay resumes instead of leaping. */
export const MAX_FRAME_MS = 100;
/** With loop on, the last frame of the clip stays this long before the clip starts again. */
export const LOOP_HOLD_MS = 1500;

/** Part of a round that plays, in ticks: from <= to, both inside the round. */
export interface Clip {
  from: number;
  to: number;
}

/**
 * Clip of a round [t0, t1]: from/to clamped into the round. A missing `from` is the round start, a
 * missing `to` the round end; a `to` at or before `from` (a typo in a URL) also means the round end.
 */
export function clipRange(round: { t0: number; t1: number }, from?: number, to?: number): Clip {
  const clamp = (v: number) => Math.max(round.t0, Math.min(round.t1, v));
  const f = from == null || !Number.isFinite(from) ? round.t0 : clamp(from);
  const t = to == null || !Number.isFinite(to) ? round.t1 : clamp(to);
  return { from: f, to: t > f ? t : round.t1 };
}

/** Where playback is: the tick, and how long it has waited on the clip's last frame (loop only). */
export interface Playhead {
  tick: number;
  heldMs: number;
}

/**
 * One animation frame: advance by dtMs of wall time at `speed` (1 = real time). Stops at clip.to
 * (done) unless loop is on; with loop it holds the last frame for LOOP_HOLD_MS, then restarts at clip.from.
 */
export function step(
  p: Playhead,
  dtMs: number,
  tickRate: number,
  speed: number,
  clip: Clip,
  loop: boolean,
): Playhead & { done: boolean } {
  const dt = Math.max(0, Math.min(dtMs, MAX_FRAME_MS));
  if (p.tick >= clip.to) {
    if (!loop) return { tick: clip.to, heldMs: 0, done: true };
    const heldMs = p.heldMs + dt;
    return heldMs >= LOOP_HOLD_MS ? { tick: clip.from, heldMs: 0, done: false } : { tick: clip.to, heldMs, done: false };
  }
  const tick = Math.min(clip.to, p.tick + (dt / 1000) * tickRate * speed);
  return { tick, heldMs: 0, done: !loop && tick >= clip.to };
}

/** The playback tick for parts of a view that follow it (OBS review strip) without re-rendering the canvas. */
export interface TickStore {
  /** set from the canvas' onTick; listeners hear only when the tick moves to another sample */
  set: (tick: number) => void;
  get: () => number;
  subscribe: (listener: () => void) => () => void;
}

/** A TickStore that rounds down to `step` ticks (one replay sample, 4 = 16 Hz), so it changes at most 16 times a second. */
export function createTickStore(initial: number, step = 4): TickStore {
  const q = (t: number) => Math.floor(t / step) * step;
  let tick = q(initial);
  const listeners = new Set<() => void>();
  return {
    set(t) {
      const v = q(t);
      if (v === tick) return;
      tick = v;
      for (const f of listeners) f();
    },
    get: () => tick,
    subscribe(f) {
      listeners.add(f);
      return () => {
        listeners.delete(f);
      };
    },
  };
}
