// Small hand-made round for the replay tests (64 tick, samples every 4 ticks from tick 1000).
import type { Replay } from "./engine";

export const EVIL = '<img src=x onerror="alert(1)">';

export function makeReplay(over: Partial<Replay> = {}): Replay {
  const frames = [1000, 1004, 1008, 1012];
  return {
    map: "de_mirage",
    round: 3,
    tick_rate: 64,
    t0: 1000,
    t1: 2000,
    round_end: 1900,
    start: 1000,
    frames,
    has_lower: false,
    smoke_r: 20,
    target_name: "jkowi",
    players: [
      { sid: "1", name: "jkowi", team: "CT", target: true, pos: [[100, 100, 0, 100, 0], [104, 100, 0, 100, 0], [108, 100, 0, 100, 0], [112, 100, 0, 100, 0]] },
      { sid: "2", name: EVIL, team: "T", target: false, pos: [[500, 500, 170, 80, 0], [500, 500, -170, 80, 0], null, null] },
    ],
    kills: [
      { tick: 1100, a: EVIL, v: "jkowi", as: "2", vs: "1", w: "ak47", hs: true, px: 1, py: 2, lvl: 0 },
      { tick: 1200, a: "jkowi", v: "x", as: "1", vs: "3", w: "m4a1", hs: false, px: 1, py: 2, lvl: 0 },
      { tick: 1300, a: "", v: "y", as: null, vs: "4", w: "world", hs: false, px: 1, py: 2, lvl: 0 },
    ],
    shots: [{ tick: 1004, s: "2" }],
    smokes: [{ start_tick: 1000, end_tick: 1500, px: 300, py: 300, lvl: 0 }],
    target_deaths: [{ tick: 1100, tags: ["lost_first_sight"] }],
    ghost: null,
    ...over,
  } as Replay;
}
