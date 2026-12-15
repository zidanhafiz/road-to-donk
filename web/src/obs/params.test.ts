import { describe, expect, it } from "vitest";
import { REPLAY_RADAR_BOX, STAGE, fitSize } from "./layout";
import { flag, intParam, isTransparent, parsePlayer, parseReplayOptions, speedParam } from "./params";

const q = (s: string) => new URLSearchParams(s);

describe("OBS query parameters", () => {
  it("reads on/off flags", () => {
    for (const on of ["1", "true", "TRUE", "yes", "on", " 1 "]) expect(flag(on)).toBe(true);
    for (const off of [null, undefined, "", "0", "false", "no", "2", "x"]) expect(flag(off)).toBe(false);
  });

  it("reads ticks as plain digits only", () => {
    expect(intParam("12345")).toBe(12345);
    expect(intParam(" 7 ")).toBe(7);
    for (const bad of [null, "", "-5", "1.5", "1e3", "abc", "12abc"]) expect(intParam(bad)).toBeUndefined();
  });

  it("clamps the speed and falls back to 1", () => {
    expect(speedParam("2")).toBe(2);
    expect(speedParam("0.5")).toBe(0.5);
    expect(speedParam("100")).toBe(8);
    expect(speedParam("0.01")).toBe(0.1);
    for (const bad of [null, "", "0", "-1", "fast", "NaN", "Infinity"]) expect(speedParam(bad)).toBe(1);
  });

  it("parses a full replay URL", () => {
    expect(
      parseReplayOptions(q("player=jkowi&ghost=ad978595%3Ajkowi%3Ar12%3A7656%3A1&rank=2&t=5000&autoplay=1&speed=2&loop=1&from=4000&to=6000")),
    ).toEqual({
      player: "jkowi",
      ghost: "ad978595:jkowi:r12:7656:1",
      rank: 2,
      t: 5000,
      autoplay: true,
      speed: 2,
      loop: true,
      from: 4000,
      to: 6000,
    });
  });

  it("uses defaults for a bare or broken replay URL", () => {
    const d = { player: undefined, ghost: undefined, rank: 1, t: undefined, autoplay: false, speed: 1, loop: false, from: undefined, to: undefined };
    expect(parseReplayOptions(q(""))).toEqual(d);
    expect(parseReplayOptions(q("player=someone&ghost=%20&rank=0&t=-1&autoplay=0&speed=x&from=a&to=1.5"))).toEqual(d);
  });

  it("reads transparent and player", () => {
    expect(isTransparent(q("transparent=1"))).toBe(true);
    expect(isTransparent(q("lang=id"))).toBe(false);
    expect(parsePlayer(q("player=donk"))).toBe("donk");
    expect(parsePlayer(q("player=<img>"))).toBeUndefined();
  });
});

describe("OBS layout", () => {
  it("fits a radar into the stage with its aspect ratio", () => {
    expect(fitSize({ width: 1024, height: 1024 }, REPLAY_RADAR_BOX)).toEqual({ width: 964, height: 964 });
    expect(fitSize({ width: 2048, height: 1024 }, REPLAY_RADAR_BOX)).toEqual({ width: 1920, height: 960 });
    expect(fitSize({ width: 0, height: 1024 }, REPLAY_RADAR_BOX)).toEqual({ width: 0, height: 0 });
  });

  it("keeps the radar inside the 1920x1080 stage", () => {
    for (const c of [{ width: 1024, height: 1024 }, { width: 2048, height: 1024 }]) {
      const s = fitSize(c, REPLAY_RADAR_BOX);
      expect(s.width).toBeLessThanOrEqual(STAGE.width);
      expect(s.height).toBeLessThanOrEqual(REPLAY_RADAR_BOX.height);
    }
  });
});
