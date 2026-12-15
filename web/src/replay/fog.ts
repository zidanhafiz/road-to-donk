// Fog of war (Phase 7 G10): what the target player knew about each enemy at a tick, from the replay
// payload's per-frame states (replay.build_fog in Python).
import type { Schemas } from "../api/client";
import { frameIndex } from "./engine";

export type Fog = Schemas["ReplayFog"];
/** "reality": everyone at the true position, unknown enemies marked as hindsight; "view": only what the player knew. */
export type FogMode = "reality" | "view";

/** Per-frame state digits of the payload. */
export const FOG = { unknown: 0, memory: 1, radar: 2, seen: 3 } as const;
export type FogState = (typeof FOG)[keyof typeof FOG];

export interface FogInfo {
  state: FogState;
  /** radar memory only: last known position (radar px, py, level) and its age in seconds */
  last?: { px: number; py: number; lvl: number; ageS: number };
}

interface Prepared {
  states: Map<string, string>;
  /** per enemy and frame: index of the memory entry in force (-1 = none) */
  memIndex: Map<string, Int32Array>;
  memory: Map<string, number[][]>;
}

const cache = new WeakMap<Fog, Prepared>();

function prepare(fog: Fog): Prepared {
  const hit = cache.get(fog);
  if (hit) return hit;
  const p: Prepared = { states: new Map(), memIndex: new Map(), memory: new Map() };
  for (const e of fog.enemies) {
    const idx = new Int32Array(e.states.length).fill(-1);
    let k = -1;
    for (let i = 0; i < idx.length; i++) {
      while (k + 1 < e.memory.length && e.memory[k + 1][0] <= i) k++;
      idx[i] = k;
    }
    p.states.set(e.sid, e.states);
    p.memIndex.set(e.sid, idx);
    p.memory.set(e.sid, e.memory);
  }
  cache.set(fog, p);
  return p;
}

/**
 * What the viewer knew about enemy `sid` at tick `cur` (the frame at or before it). null when the
 * player is not an enemy in the fog data (teammates, the viewer).
 */
export function fogAt(fog: Fog, sid: string, cur: number, frames: number[], tickRate: number): FogInfo | null {
  const p = prepare(fog);
  const states = p.states.get(sid);
  if (states == null) return null;
  const i = frameIndex(cur, frames);
  const state = Number(states[i] ?? "0") as FogState;
  if (state !== FOG.memory) return { state };
  const k = p.memIndex.get(sid)![i];
  const m = k >= 0 ? p.memory.get(sid)![k] : null;
  if (!m) return { state: FOG.unknown };
  return { state, last: { px: m[1], py: m[2], lvl: m[3], ageS: Math.max(0, (cur - m[4]) / tickRate) } };
}

/** Opacity of a last-known-position marker: full when fresh, fading to MIN_MEMORY_ALPHA at the memory limit. */
export const MIN_MEMORY_ALPHA = 0.25;
export function memoryAlpha(ageS: number, memoryS: number): number {
  if (memoryS <= 0) return MIN_MEMORY_ALPHA;
  return Math.max(MIN_MEMORY_ALPHA, Math.min(1, 1 - (ageS / memoryS) * (1 - MIN_MEMORY_ALPHA)));
}
