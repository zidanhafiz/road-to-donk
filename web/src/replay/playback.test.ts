import { describe, expect, it } from "vitest";
import { LOOP_HOLD_MS, MAX_FRAME_MS, clipRange, createTickStore, step } from "./playback";

const round = { t0: 1000, t1: 2000 };

describe("clipRange", () => {
  it("defaults to the whole round", () => {
    expect(clipRange(round)).toEqual({ from: 1000, to: 2000 });
  });

  it("clamps from/to into the round", () => {
    expect(clipRange(round, 500, 9000)).toEqual({ from: 1000, to: 2000 });
    expect(clipRange(round, 1200, 1500)).toEqual({ from: 1200, to: 1500 });
  });

  it("treats a reversed or empty range as 'to the round end'", () => {
    expect(clipRange(round, 1500, 1200)).toEqual({ from: 1500, to: 2000 });
    expect(clipRange(round, 1500, 1500)).toEqual({ from: 1500, to: 2000 });
    expect(clipRange(round, 1500, 300)).toEqual({ from: 1500, to: 2000 }); // clamped to t0, still before from
  });

  it("ignores non-finite values", () => {
    expect(clipRange(round, Number.NaN, Number.POSITIVE_INFINITY)).toEqual({ from: 1000, to: 2000 });
  });

  it("keeps a clip that starts on the last tick valid (from = to = t1)", () => {
    expect(clipRange(round, 2000)).toEqual({ from: 2000, to: 2000 });
  });
});

describe("step", () => {
  const clip = { from: 1000, to: 1100 };

  it("advances at tick rate times speed", () => {
    expect(step({ tick: 1000, heldMs: 0 }, 50, 64, 1, clip, false)).toEqual({ tick: 1003.2, heldMs: 0, done: false });
    expect(step({ tick: 1000, heldMs: 0 }, 50, 64, 2, clip, false).tick).toBeCloseTo(1006.4);
  });

  it("caps one frame, so a long pause does not leap", () => {
    const a = step({ tick: 1000, heldMs: 0 }, 5000, 64, 1, clip, false);
    expect(a.tick).toBeCloseTo(1000 + (MAX_FRAME_MS / 1000) * 64);
  });

  it("stops at the clip end without loop", () => {
    expect(step({ tick: 1099, heldMs: 0 }, 50, 64, 1, clip, false)).toEqual({ tick: 1100, heldMs: 0, done: true });
    expect(step({ tick: 1100, heldMs: 0 }, 50, 64, 1, clip, false).done).toBe(true);
  });

  it("with loop holds the last frame, then starts the clip again", () => {
    let p = step({ tick: 1099, heldMs: 0 }, 50, 64, 1, clip, true);
    expect(p).toEqual({ tick: 1100, heldMs: 0, done: false });
    let frames = 0;
    while (p.tick === 1100 && frames < 1000) {
      p = step(p, 16, 64, 1, clip, true);
      frames++;
    }
    expect(p).toEqual({ tick: 1000, heldMs: 0, done: false });
    expect(frames * 16).toBeGreaterThanOrEqual(LOOP_HOLD_MS);
    expect(frames * 16).toBeLessThan(LOOP_HOLD_MS + 32);
  });

  it("never goes backwards on a negative frame time", () => {
    expect(step({ tick: 1050, heldMs: 0 }, -20, 64, 1, clip, false).tick).toBe(1050);
  });
});

describe("tick store", () => {
  it("tells listeners only when the tick moves to another sample", () => {
    const store = createTickStore(1003);
    expect(store.get()).toBe(1000);
    let heard = 0;
    const off = store.subscribe(() => heard++);
    store.set(1002);
    expect(heard).toBe(0);
    store.set(1004.5);
    expect(store.get()).toBe(1004);
    expect(heard).toBe(1);
    off();
    store.set(1100);
    expect(heard).toBe(1);
    expect(store.get()).toBe(1100);
  });
});
