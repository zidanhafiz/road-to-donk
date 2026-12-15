// Small hand-made Game Review for the tests: round 3 of replay/fixture.ts (64 tick, t0 1000, t1 2000).
import { EVIL } from "../replay/fixture";
import type { Moment, RoundReview } from "./model";

const moment = (over: Partial<Moment>): Moment => ({
  idx: 0, type: "kill", tick: 1100, clock_s: 1.56, label: "good", evaluated: true, reasons: [], context: [], params: {},
  wp_before: 0.5, wp_after: 0.62, wp_delta: 0.12, wp_n: 100, first_seen_tick: null, goto_tick: 1000, opponent: null,
  weapon: "ak47", grenade: null, trade: null, team_kill: false, after_round_end: false, text: [], ...over,
});

const item = (key: string, params: Record<string, number | string> = {}) => ({ key, params, hindsight: key.startsWith("hindsight.") });

export function makeReview(over: Partial<RoundReview> = {}): RoundReview {
  return {
    demo_id: "abc", round: 3, player: "jkowi", player_name: "jkowi", side: "CT", result: "loss", tick_rate: 64,
    steps: [
      { tick: 1000, clock_s: 0, event: "freeze_end", wp: 0.537, wp_n: 640, wp_level: 0, alive_own: 5, alive_enemy: 5, bomb_planted: false },
      { tick: 1200, clock_s: 3.13, event: "kill", wp: 0.71, wp_n: 230, wp_level: 0, alive_own: 5, alive_enemy: 4, bomb_planted: false },
      { tick: 1500, clock_s: 7.81, event: "plant", wp: 0.42, wp_n: 12, wp_level: 2, alive_own: 5, alive_enemy: 4, bomb_planted: true },
      { tick: 1900, clock_s: 14.06, event: "round_end", wp: 0, wp_n: null, wp_level: -1, alive_own: 0, alive_enemy: 2, bomb_planted: true },
    ],
    moments: [
      moment({ idx: 0, type: "grenade", tick: 1050, clock_s: 0.78, label: "good", evaluated: false, context: ["grenade"],
        params: { grenade: { grenade: "smoke" } }, grenade: "smoke", wp_before: 0.537, wp_after: 0.537, wp_delta: 0,
        text: [item("moment.grenade.thrown", { grenade: "smoke" })] }),
      moment({ idx: 1, type: "kill", tick: 1200, clock_s: 3.13, label: "great", reasons: ["high_impact"], context: ["saw_first"],
        wp_before: 0.537, wp_after: 0.71, wp_delta: 0.173, first_seen_tick: 1180, opponent: EVIL,
        text: [item("moment.kill.change", { wp_before_pct: 55, wp_after_pct: 70 }), item("verdict.great"),
          item("context.saw_first.lead", { lead_ms: 300 })] }),
      moment({ idx: 2, type: "death", tick: 1700, clock_s: 10.94, label: "blunder", reasons: ["crossfire", "moving_shot"],
        context: ["not_traded"], wp_before: 0.42, wp_after: 0.12, wp_delta: -0.3, opponent: "enemyB",
        text: [item("moment.death.change", { wp_before_pct: 40, wp_after_pct: 10 }), item("verdict.blunder"),
          item("reason.moving_shot.last", { speed: 140, limit: 82 }), item("context.not_traded.alive", { teammates_alive: 2 }),
          item("hindsight.crossfire.count", { viewers: 2 })] }),
    ],
    decisive_idx: 2,
    buy: "full",
    card: [item("round.header", { round: 3, side: "CT", buy: "full", result: "lost" }),
      item("round.decisive", { type: "death", label: "blunder", delta_pp: -30 }), item("round.lost_errors", { n: 1 })],
    ...over,
  };
}
