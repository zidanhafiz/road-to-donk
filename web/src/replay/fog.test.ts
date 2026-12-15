import { describe, expect, it } from "vitest";
import { FOG, type Fog, fogAt, memoryAlpha } from "./fog";

const frames = [1000, 1004, 1008, 1012, 1016];
const fog: Fog = {
  viewer: "1",
  memory_s: 10,
  enemies: [
    // radar, memory (last known at tick 1003), memory (moved: last known at 1006), seen, unknown
    { sid: "2", states: "21130", memory: [[1, 50, 60, 0, 1003], [2, 70, 80, 1, 1006]] },
  ],
};

describe("fog of war lookup", () => {
  it("reads the state of the frame at or before the tick", () => {
    expect(fogAt(fog, "2", 1000, frames, 64)?.state).toBe(FOG.radar);
    expect(fogAt(fog, "2", 1013, frames, 64)?.state).toBe(FOG.seen);
    expect(fogAt(fog, "2", 1016, frames, 64)?.state).toBe(FOG.unknown);
  });

  it("gives the last known position of a memory stretch and its age", () => {
    expect(fogAt(fog, "2", 1004, frames, 64)).toEqual({ state: FOG.memory, last: { px: 50, py: 60, lvl: 0, ageS: 1 / 64 } });
    expect(fogAt(fog, "2", 1010, frames, 64)?.last).toEqual({ px: 70, py: 80, lvl: 1, ageS: 4 / 64 });
  });

  it("knows nothing about players outside the enemy list (teammates, the viewer)", () => {
    expect(fogAt(fog, "1", 1004, frames, 64)).toBeNull();
  });

  it("fades a last known position with its age", () => {
    expect(memoryAlpha(0, 10)).toBe(1);
    expect(memoryAlpha(5, 10)).toBeCloseTo(0.625);
    expect(memoryAlpha(10, 10)).toBeCloseTo(0.25);
    expect(memoryAlpha(30, 10)).toBe(0.25);
  });
});
