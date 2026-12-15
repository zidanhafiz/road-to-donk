import { describe, expect, it } from "vitest";
import { COACH_SLOW_BEFORE_S, COACH_SLOW_SPEED, COACH_STOP_LABELS, coachSpeed, coachStops, nextStop, passedStop, prevStop } from "./coach";
import { makeReview } from "./fixture";
import { type Moment, JUMP_BEFORE_S } from "./model";

// fixture: grenade (not judged) at 1050, great kill at 1200 (first sight 1180), blunder death at 1700; t0 1000, 64 tick
const R = makeReview();
const T0 = 1000;
const TR = 64;
const stops = coachStops(R.moments, T0, TR);

describe("which moments coaching stops at", () => {
  it("stops at inaccuracy, mistake, blunder and great; never at moments that are not judged", () => {
    expect([...COACH_STOP_LABELS].sort()).toEqual(["blunder", "great", "inaccuracy", "mistake"]);
    expect(stops.map((s) => s.idx)).toEqual([1, 2]); // the grenade is skipped
    const base = R.moments[2];
    const at = (label: Moment["label"], evaluated = true) => coachStops([{ ...base, label, evaluated }], T0, TR).length;
    expect(["inaccuracy", "mistake", "blunder", "great"].map((l) => at(l as Moment["label"]))).toEqual([1, 1, 1, 1]);
    expect(at("good")).toBe(0);
    expect(at("neutral")).toBe(0);
    expect(at("blunder", false)).toBe(0);
  });

  it("takes another label list from one place, and sorts the stops by time", () => {
    const reversed = [...R.moments].reverse();
    expect(coachStops(reversed, T0, TR).map((s) => s.idx)).toEqual([1, 2]);
    expect(coachStops(R.moments, T0, TR, ["blunder"]).map((s) => s.idx)).toEqual([2]);
  });

  it("pauses on the moment's tick and jumps to the moments panel's jump point", () => {
    expect(stops.map((s) => s.tick)).toEqual([1200, 1700]);
    expect(stops[1].jump).toBe(1700 - JUMP_BEFORE_S * TR);
    expect(stops[0].jump).toBe(T0); // 3 s before first sight would be before the round
  });
});

describe("slow-down window", () => {
  it("starts COACH_SLOW_BEFORE_S before first sight (or the moment) and ends at the stop", () => {
    expect(stops[0].slowFrom).toBe(1180 - COACH_SLOW_BEFORE_S * TR);
    expect(stops[1].slowFrom).toBe(1700 - COACH_SLOW_BEFORE_S * TR);
    expect(coachSpeed(stops, stops[0].slowFrom - 1, 1)).toBe(1);
    expect(coachSpeed(stops, stops[0].slowFrom, 1)).toBe(COACH_SLOW_SPEED);
    expect(coachSpeed(stops, 1199, 2)).toBe(COACH_SLOW_SPEED);
    expect(coachSpeed(stops, 1200, 1)).toBe(1); // at the stop itself: continue plays at full speed again
    expect(coachSpeed(stops, 1199, 0.25)).toBe(0.25); // a slower speed picked by the user is kept
    expect(coachSpeed([], 1199, 1)).toBe(1);
  });

  it("never starts the window before the round", () => {
    const early = { ...R.moments[1], tick: 1010, first_seen_tick: 1005 };
    expect(coachStops([early], T0, TR)[0].slowFrom).toBe(T0);
  });
});

describe("pausing at a stop", () => {
  it("pauses when a frame of playback passes a stop, not again after continuing from it", () => {
    expect(passedStop(stops, 1190, 1210)?.idx).toBe(1);
    expect(passedStop(stops, 1190, 1200)?.idx).toBe(1); // landing on it exactly
    expect(passedStop(stops, 1200, 1210)).toBeNull(); // paused on it, then continued
    expect(passedStop(stops, 1100, 1800)?.idx).toBe(1); // the earliest of several
    expect(passedStop(stops, 1710, 1800)).toBeNull();
  });
});

describe("next / previous moment", () => {
  it("goes by the stop playback is at", () => {
    expect(nextStop(stops, 1200, 0)).toBe(1); // paused on the first
    expect(nextStop(stops, 1700, 1)).toBeNull(); // the last one
    expect(prevStop(stops, 1700, 1)).toBe(0); // paused on the second: the one before
    expect(prevStop(stops, 1508, 1)).toBe(0); // jumped to the second's lead-up: the one before
    expect(prevStop(stops, 1750, 1)).toBe(1); // played on past it: the same one again
    expect(prevStop(stops, 1200, 0)).toBeNull();
    expect(nextStop(stops, T0, 0)).toBe(1); // jumped to the first's lead-up: next is the second
  });

  it("goes by position after a manual seek", () => {
    expect(nextStop(stops, 1100, null)).toBe(0);
    expect(nextStop(stops, 1300, null)).toBe(1);
    expect(nextStop(stops, 1800, null)).toBeNull();
    expect(prevStop(stops, 1100, null)).toBeNull();
    expect(prevStop(stops, 1300, null)).toBe(0);
    expect(prevStop(stops, 1800, null)).toBe(1);
    expect(nextStop([], 1100, null)).toBeNull();
    expect(prevStop([], 1100, null)).toBeNull();
  });
});
