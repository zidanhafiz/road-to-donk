import { describe, expect, it } from "vitest";
import { deathTagBars, sharedMax, filtersFromParams, panelBars, withFilter, type GroupDeathRates, type GroupMechanics } from "./benchmark";

const mech = (group: GroupMechanics["group"], over: Partial<GroupMechanics> = {}): GroupMechanics => ({
  group, engaged: 100, n_xh: 90, xh_med_deg: 3, xh_p75_deg: 7, pct_xh_lt5: 60, n_ttd: 80, ttd_med_ms: 500, n_tts: 95,
  tts_med_ms: 375, speed_shot_med: 50, n_acc: 95, pct_acc_speed: 60, pct_edge: 8, pct_duel_win: 41, ...over,
});

describe("benchmark filters in the URL", () => {
  it("reads map, weapon and appear; ignores unknown weapon/appear values", () => {
    expect(filtersFromParams(new URLSearchParams("map=mirage&weapon=rifle&appear=edge&lang=id")))
      .toEqual({ map: "mirage", weapon: "rifle", appear: "edge" });
    expect(filtersFromParams(new URLSearchParams("weapon=knife&appear=behind&map="))).toEqual({});
  });

  it("changes one filter and keeps other parameters such as ?lang=", () => {
    const p = new URLSearchParams("lang=id&map=mirage");
    expect(withFilter(p, "weapon", "sniper").toString()).toBe("lang=id&map=mirage&weapon=sniper");
    expect(withFilter(p, "map", "").toString()).toBe("lang=id"); // "all" removes the filter
    expect(p.toString()).toBe("lang=id&map=mirage"); // not mutated
  });
});

describe("bars per group", () => {
  it("orders groups jkowi, donk FACEIT, donk pro, with duels as n", () => {
    const rows = [mech("donk pro", { xh_med_deg: 2.7, engaged: 1252 }), mech("jkowi", { xh_med_deg: 3.2 }), mech("donk FACEIT", { xh_med_deg: 2.6 })];
    expect(panelBars(rows, "xh_med_deg")).toEqual([
      { group: "jkowi", v: 3.2, n: 100 },
      { group: "donk FACEIT", v: 2.6, n: 100 },
      { group: "donk pro", v: 2.7, n: 1252 },
    ]);
  });

  it("turns death rates into one chart per tag, in API tag order, with deaths as n", () => {
    const rates: GroupDeathRates[] = [
      { group: "donk FACEIT", deaths: 163, priority_mean: 1.8, pct: { lost_first_sight: 7, moving_shot: 6 } },
      { group: "jkowi", deaths: 155, priority_mean: 2, pct: { lost_first_sight: 8, moving_shot: null } },
    ];
    expect(deathTagBars(rates)).toEqual([
      { tag: "lost_first_sight", bars: [{ group: "jkowi", v: 8, n: 155 }, { group: "donk FACEIT", v: 7, n: 163 }] },
      { tag: "moving_shot", bars: [{ group: "jkowi", v: null, n: 155 }, { group: "donk FACEIT", v: 6, n: 163 }] },
    ]);
    expect(deathTagBars([])).toEqual([]);
  });
});

describe("shared scale of the death-tag charts", () => {
  it("rounds the largest share up to 10, between 10 and 100", () => {
    const bars = (...v: (number | null)[]) => [{ tag: "t", bars: v.map((x) => ({ group: "jkowi" as const, v: x, n: 1 })) }];
    expect(sharedMax(bars(8, 72, null))).toBe(80);
    expect(sharedMax(bars(70))).toBe(70);
    expect(sharedMax(bars(0, null))).toBe(10);
    expect(sharedMax(bars(100))).toBe(100);
    expect(sharedMax([])).toBe(10);
  });
});
