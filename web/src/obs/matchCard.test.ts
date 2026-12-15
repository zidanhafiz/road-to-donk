import { describe, expect, it } from "vitest";
import { type TagCompare, kdRatio, mapName, mechanicsByColumn, roundHalfEven, topDeathCauses, verdict } from "./matchCard";

const tag = (t: string, n: number, usual: number | null = 10): TagCompare => ({
  tag: t,
  n_this: n,
  deaths_this: 13,
  pct_this: (100 * n) / 13,
  pct_other_matches: usual,
  pct_donk_faceit: 5,
});

describe("match card helpers", () => {
  it("names maps without the prefix", () => {
    expect(mapName("nuke")).toBe("Nuke");
    expect(mapName("de_mirage")).toBe("Mirage");
    expect(mapName("")).toBe("");
  });

  it("rounds half to even like the page and Python", () => {
    expect(roundHalfEven(62.5, 0)).toBe(62);
    expect(roundHalfEven(63.5, 0)).toBe(64);
    expect(roundHalfEven(4.25, 1)).toBe(4.2);
    expect(roundHalfEven(4.26, 1)).toBe(4.3);
    expect(roundHalfEven(-2.5, 0)).toBe(-2);
  });

  it("compares with the usual in the metric's direction", () => {
    const lower = { digits: 0, lowerIsBetter: true };
    const higher = { digits: 0, lowerIsBetter: false };
    expect(verdict(516, 484, lower)).toBe("worse");
    expect(verdict(400, 484, lower)).toBe("better");
    expect(verdict(57, 39, higher)).toBe("better");
    expect(verdict(30, 39, higher)).toBe("worse");
    expect(verdict(62.5, 62, higher)).toBe("same"); // both show as 62
    expect(verdict(4.71, 4.74, { digits: 1, lowerIsBetter: true })).toBe("same"); // 4.7 vs 4.7
    expect(verdict(null, 3, lower)).toBeNull();
    expect(verdict(3, undefined, lower)).toBeNull();
  });

  it("picks the comparison rows", () => {
    const row = (r: string) => ({ row: r, engaged: 1, xh_med_deg: 1, ttd_med_ms: 1, tts_med_ms: 1, pct_acc_speed: 1, pct_edge: 1, pct_duel_win: 1 }) as never;
    const by = mechanicsByColumn([row("this_match"), row("donk_faceit_map"), row("donk_faceit")]);
    expect(Object.keys(by).sort()).toEqual(["donk_faceit", "donk_faceit_map", "this_match"]);
    expect(mechanicsByColumn([row("other")])).toEqual({});
  });

  it("lists the top death causes without not_traded or empty tags", () => {
    const tags = [tag("lost_first_sight", 1), tag("seen_from_edge", 3), tag("crossfire", 2), tag("flashed", 0), tag("not_traded", 10), tag("moving_shot", 1, 5)];
    expect(topDeathCauses(tags).map((t) => t.tag)).toEqual(["seen_from_edge", "crossfire", "moving_shot"]);
    expect(topDeathCauses([tag("not_traded", 9)])).toEqual([]);
  });

  it("computes K/D", () => {
    expect(kdRatio(18, 14)).toBeCloseTo(1.2857);
    expect(kdRatio(5, 0)).toBe(5);
    expect(kdRatio(null, 3)).toBeNull();
  });
});
