import { describe, expect, it } from "vitest";
import { makeReview } from "./fixture";
import {
  activeMoment,
  deltaText,
  displayPct,
  leftPct,
  markedSteps,
  mmss,
  momentJump,
  parseReviewOptions,
  stepArea,
  stepIndex,
  stepPath,
  withReviewOptions,
} from "./model";

const R = makeReview();

describe("eval bar", () => {
  it("rounds the win chance to 5 % for display", () => {
    expect([0, 0.024, 0.025, 0.537, 0.71, 0.974, 1].map(displayPct)).toEqual([0, 0, 5, 55, 70, 95, 100]);
  });

  it("finds the step in force at a tick (a value holds until the next step)", () => {
    expect(stepIndex(R.steps, 900)).toBe(0); // before the first step: the first
    expect(stepIndex(R.steps, 1000)).toBe(0);
    expect(stepIndex(R.steps, 1199)).toBe(0);
    expect(stepIndex(R.steps, 1200)).toBe(1);
    expect(stepIndex(R.steps, 1600)).toBe(2);
    expect(stepIndex(R.steps, 5000)).toBe(3);
  });

  it("draws a step line on the round's time axis, ending at the round end", () => {
    // x: (tick - 1000) / 10 %; y: 100 - rounded %
    expect(stepPath(R.steps, 1000, 2000)).toBe("M0 45 H20 V30 H50 V60 H90 V100 H100");
    expect(stepArea(R.steps, 1000, 2000)).toBe("M0 45 H20 V30 H50 V60 H90 V100 H100 V50 H0 Z");
    expect(stepPath([], 1000, 2000)).toBe("");
    expect(leftPct(500, 1000, 2000)).toBe(0);
    expect(leftPct(2500, 1000, 2000)).toBe(100);
  });

  it("marks kills, the plant and the round end, not the freeze end", () => {
    expect(markedSteps(R.steps).map((s) => s.event)).toEqual(["kill", "plant", "round_end"]);
  });
});

describe("moments", () => {
  it("jumps a few seconds before first sight (or the moment), never before the round", () => {
    const [grenade, kill] = R.moments;
    expect(momentJump(kill, 900, 64)).toBe(1180 - 3 * 64);
    expect(momentJump(kill, 1000, 64)).toBe(1000);
    expect(momentJump(grenade, 1000, 64)).toBe(1000);
  });

  it("highlights the moment being watched, none between moments", () => {
    expect(activeMoment(R.moments, 1010, 1000, 64)).toBe(0); // grenade and kill windows: the next one to come
    expect(activeMoment(R.moments, 1100, 1000, 64)).toBe(1); // grenade just passed, the kill is coming
    expect(activeMoment(R.moments, 1200, 1000, 64)).toBe(1);
    expect(activeMoment(R.moments, 1400, 1000, 64)).toBe(null);
    expect(activeMoment(R.moments, 1700 + 2 * 64, 1000, 64)).toBe(2);
    expect(activeMoment(R.moments, 1700 + 2 * 64 + 1, 1000, 64)).toBe(null);
  });

  it("writes the change between two rounded values with a sign", () => {
    expect(deltaText(0.537, 0.71)).toBe("+15");
    expect(deltaText(0.42, 0.12)).toBe("−30");
    expect(deltaText(0.5, 0.51)).toBe("0");
    expect(mmss(75.9)).toBe("1:15");
    expect(mmss(null)).toBe("–");
  });
});

describe("review options in the URL", () => {
  const q = (s: string) => new URLSearchParams(s);
  it("defaults to eval bar and moments on, fog the player's view", () => {
    expect(parseReviewOptions(q(""))).toEqual({ evalBar: true, moments: true, fog: "view" });
    expect(parseReviewOptions(q("eval=0&moments=0&fog=reality"))).toEqual({ evalBar: false, moments: false, fog: "reality" });
    expect(parseReviewOptions(q("fog=nonsense&eval=1"))).toEqual({ evalBar: true, moments: true, fog: "view" });
  });

  it("changes one option and keeps the other params; defaults are left out of the URL", () => {
    const base = q("player=jkowi&ghost=g1&t=500");
    expect(withReviewOptions(base, { fog: "reality" }).toString()).toBe("player=jkowi&ghost=g1&t=500&fog=reality");
    expect(withReviewOptions(q("fog=reality&eval=0"), { fog: "view", evalBar: true }).toString()).toBe("");
    expect(withReviewOptions(q(""), { moments: false }).toString()).toBe("moments=0");
  });
});
