import { describe, expect, it } from "vitest";
import { type CanvasText, drawFrame } from "./draw";
import { EVIL, makeReplay } from "./fixture";

const TEXT: CanvasText = { upper: "upper", lower: "lower", world: "world", donkEnemy: "donk's enemy", donkGhost: "donk (ghost)" };

/** A 2D context that records calls instead of drawing. */
function recorder() {
  const calls: { fn: string; args: unknown[] }[] = [];
  const ctx = new Proxy({} as Record<string, unknown>, {
    get(target, prop: string) {
      if (prop in target) return target[prop];
      if (prop === "measureText") return (t: string) => ({ width: t.length * 10 });
      return (...args: unknown[]) => calls.push({ fn: prop, args });
    },
    set(target, prop: string, value) {
      target[prop] = value;
      return true;
    },
  });
  return { ctx: ctx as unknown as CanvasRenderingContext2D, calls };
}

const texts = (calls: { fn: string; args: unknown[] }[]) => calls.filter((c) => c.fn === "fillText").map((c) => c.args[0]);

describe("canvas drawing", () => {
  it("draws player names, including hostile ones, only as canvas text", () => {
    const alive = recorder();
    drawFrame(alive.ctx, makeReplay(), 1002, { upper: null, lower: null }, TEXT);
    expect(texts(alive.calls)).toContain("jkowi"); // the target: name only
    expect(texts(alive.calls)).toContain(`${EVIL} 80`); // others: name + health
    const { ctx, calls } = recorder();
    drawFrame(ctx, makeReplay(), 1150, { upper: null, lower: null }, TEXT); // after the kill; the dead are not drawn
    expect(texts(calls)).not.toContain(`${EVIL} 80`);
    expect(texts(calls)).toContain(`${EVIL} → jkowi  (ak47, HS)`); // kill feed
    // the only text sinks are fillText/strokeText; nothing here can reach the DOM
    expect(new Set(calls.map((c) => c.fn)).has("insertAdjacentHTML")).toBe(false);
  });

  it("names the world as the killer when there is no attacker", () => {
    const { ctx, calls } = recorder();
    drawFrame(ctx, makeReplay(), 1310, { upper: null, lower: null }, TEXT);
    expect(texts(calls)).toContain("world → y  (world)");
  });

  it("labels the two levels only on two-level maps", () => {
    const one = recorder();
    drawFrame(one.ctx, makeReplay(), 1000, { upper: null, lower: null }, TEXT);
    expect(texts(one.calls)).not.toContain("upper");
    const two = recorder();
    drawFrame(two.ctx, makeReplay({ has_lower: true }), 1000, { upper: null, lower: null }, TEXT);
    expect(texts(two.calls)).toEqual(expect.arrayContaining(["upper", "lower"]));
  });

  it("draws the ghost and its enemy only while the ghost track runs", () => {
    const ghost = {
      frames: [1400, 1404], step: 4, seen: 1400, source: "faceit", demo_id: "g", round: 1, outcome: "won", distance: 1,
      donk: { team: "T", pos: [[10, 10, 0, 100, 0], [12, 10, 0, 100, 0]] },
      enemy: { team: "CT", pos: [[50, 50, 0, 100, 0], [50, 50, 0, 100, 0]] },
      kills: [], shots: [],
    };
    const P = makeReplay({ ghost: ghost as never });
    const during = recorder();
    drawFrame(during.ctx, P, 1402, { upper: null, lower: null }, TEXT);
    expect(texts(during.calls)).toEqual(expect.arrayContaining(["donk (ghost)", "donk's enemy"]));
    const after = recorder();
    drawFrame(after.ctx, P, 1500, { upper: null, lower: null }, TEXT);
    expect(texts(after.calls)).not.toContain("donk (ghost)");
  });
});

describe("fog of war on the canvas", () => {
  // enemy "2": unknown at frame 0, seen at frame 1, radar memory at frame 2 (last known at 300, 310)
  const fog = { viewer: "1", memory_s: 10, enemies: [{ sid: "2", states: "031", memory: [[2, 300, 310, 0, 1006]] }] };
  const P = makeReplay({ fog });
  const R = { upper: null, lower: null };
  const arcs = (calls: { fn: string; args: unknown[] }[]) => calls.filter((c) => c.fn === "arc").map((c) => [c.args[0], c.args[1]]);

  it("draws everyone as before when the fog is off", () => {
    const { ctx, calls } = recorder();
    drawFrame(ctx, P, 1000, R, TEXT);
    expect(texts(calls)).toContain(`${EVIL} 80`);
    expect(calls.some((c) => c.fn === "setLineDash" && (c.args[0] as number[]).length)).toBe(false);
  });

  it("your view: hides an unknown enemy, draws a remembered one at its last known position", () => {
    const unknown = recorder();
    drawFrame(unknown.ctx, P, 1000, R, TEXT, { fog: "view" });
    expect(texts(unknown.calls)).not.toContain(`${EVIL} 80`);
    expect(texts(unknown.calls).some((s) => String(s).startsWith(EVIL))).toBe(false);
    expect(texts(unknown.calls)).toContain("jkowi"); // the player is always drawn
    const memory = recorder();
    drawFrame(memory.ctx, P, 1008, R, TEXT, { fog: "view" });
    expect(texts(memory.calls)).toEqual(expect.arrayContaining(["?", EVIL])); // name only: health was not known
    expect(arcs(memory.calls)).toContainEqual([300, 310]);
    expect(arcs(memory.calls)).not.toContainEqual([500, 500]); // not at the true position
    const seen = recorder();
    drawFrame(seen.ctx, P, 1004, R, TEXT, { fog: "view" });
    expect(texts(seen.calls)).toContain(EVIL); // seen: true position, no health
    expect(arcs(seen.calls)).toContainEqual([500, 500]);
  });

  it("reality: everyone at the true position, the unknown enemy marked as hindsight", () => {
    const { ctx, calls } = recorder();
    drawFrame(ctx, P, 1000, R, TEXT, { fog: "reality" });
    expect(texts(calls)).toContain(`${EVIL} 80`);
    expect(arcs(calls)).toContainEqual([500, 500]);
    expect(calls.some((c) => c.fn === "setLineDash" && (c.args[0] as number[]).length)).toBe(true); // dashed ring
  });

  it("is off for a replay without fog data, whatever the option", () => {
    const { ctx, calls } = recorder();
    drawFrame(ctx, makeReplay({ fog: null }), 1000, R, TEXT, { fog: "view" });
    expect(texts(calls)).toContain(`${EVIL} 80`);
  });
});
