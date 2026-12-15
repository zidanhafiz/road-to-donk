import { describe, expect, it } from "vitest";
import { clock, frameIndex, jumpBefore, killFeed, lerpAngle, posAt, timelineMarks, xOf } from "./engine";
import { makeReplay } from "./fixture";

const frames = [1000, 1004, 1008, 1012];

describe("replay engine", () => {
  it("finds the last sample at or before a tick", () => {
    expect(frameIndex(900, frames)).toBe(0);
    expect(frameIndex(1000, frames)).toBe(0);
    expect(frameIndex(1003.9, frames)).toBe(0);
    expect(frameIndex(1004, frames)).toBe(1);
    expect(frameIndex(5000, frames)).toBe(3);
    expect(frameIndex(1, [])).toBe(0);
  });

  it("turns the short way round", () => {
    expect(lerpAngle(170, -170, 0.5)).toBeCloseTo(180); // through 180, not through 0
    expect(lerpAngle(-170, 170, 0.5)).toBeCloseTo(-180);
    expect(lerpAngle(10, 30, 0.25)).toBeCloseTo(15);
  });

  it("interpolates between samples", () => {
    const track = { pos: [[100, 100, 0, 100, 0], [104, 200, 90, 90, 0]] };
    expect(posAt(track, 1002, frames, 4)).toEqual([102, 150, 45, 100, 0]);
    expect(posAt(track, 1004, frames, 4)).toEqual([104, 200, 90, 90, 0]);
  });

  it("jumps instead of sliding across a level change, and hides the dead", () => {
    const track = { pos: [[100, 100, 0, 100, 0], [900, 900, 0, 100, 1], null] };
    expect(posAt(track, 1002, frames, 4)).toEqual([100, 100, 0, 100, 0]);
    expect(posAt(track, 1009, frames, 4)).toBeNull();
    expect(xOf(10, 1)).toBe(1034);
  });

  it("keeps players at their last sample but shows the ghost only within its track", () => {
    const track = { pos: [[1, 1, 0, 100, 0], [2, 2, 0, 100, 0], [3, 3, 0, 100, 0], [4, 4, 0, 100, 0]] };
    expect(posAt(track, 9999, frames, 4)?.[0]).toBe(4);
    expect(posAt(track, 9999, frames, 4, true)).toBeNull();
    expect(posAt(track, 999, frames, 4, true)).toBeNull();
    expect(posAt(track, 1014, frames, 4, true)?.[0]).toBe(4); // within one step after the last sample
  });

  it("marks deaths, kills, other kills and the ghost sync point", () => {
    const P = makeReplay();
    expect(timelineMarks(P).map((m) => [m.kind, m.left])).toEqual([["death", 10], ["kill", 20], ["other", 30]]);
    expect(timelineMarks(P)[0].tags).toEqual(["lost_first_sight"]);
    const G = makeReplay({ ghost: { seen: 1500 } as never });
    expect(timelineMarks(G).at(-1)).toMatchObject({ kind: "sync", left: 50 });
  });

  it("feeds the last 5 kills of the past 8 seconds", () => {
    const P = makeReplay();
    expect(killFeed(P, 1250).map((k) => k.tick)).toEqual([1100, 1200]);
    expect(killFeed(P, 1100 + 8 * 64).map((k) => k.tick)).toEqual([1200, 1300]);
    const many = makeReplay({ kills: Array.from({ length: 7 }, (_, i) => ({ ...P.kills[1], tick: 1000 + i })) });
    expect(killFeed(many, 1010).map((k) => k.tick)).toEqual([1002, 1003, 1004, 1005, 1006]);
  });

  it("counts the clock from freeze end and flags the after-round", () => {
    const P = makeReplay();
    expect(clock(P, 1000 + 75 * 64)).toEqual({ text: "1:15", ended: true });
    expect(clock(P, 1064)).toEqual({ text: "0:01", ended: false });
    expect(jumpBefore(P, 1100)).toBe(1000);
    expect(jumpBefore(P, 1500)).toBe(1500 - 192);
  });
});
