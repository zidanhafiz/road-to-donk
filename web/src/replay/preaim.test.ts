import { describe, expect, it } from "vitest";
import { makeReplay } from "./fixture";
import { CONE_RADIUS, type PreaimMap, cellAt, coneAlpha, cones, drawPreaim, makeLayer, worldOf } from "./preaim";
import { viewedSide } from "./usePreaim";

// Radar transform of the fixture map: px = (x + 3000) / 5, py = (2000 - y) / 5; cells of 200 units
const MAP: PreaimMap = {
  map: "mirage",
  side: "CT",
  source: "all",
  version: 1,
  cell_units: 200,
  window_deg: 30,
  min_share: 0.1,
  min_samples: 40,
  min_demos: 2,
  sample_hz: 8,
  pos_x: -3000,
  pos_y: 2000,
  scale: 5,
  lower_max: null,
  cells: [
    // the fixture's target stands at px 100-112, py 100: world x -2500..-2440, y 1500 -> cell (-13, 7)
    { layer: 0, cx: -13, cy: 7, n: 120, demos: 3, angles: [[90, 0.7], [0, 0.2]] },
    { layer: 1, cx: -13, cy: 7, n: 50, demos: 2, angles: [[180, 1]] },
  ],
};

const layer = () => makeLayer(MAP, "not enough donk data here");

/** A 2D context that records calls and property writes instead of drawing. */
function recorder() {
  const calls: { fn: string; args: unknown[] }[] = [];
  const ctx = new Proxy({} as Record<string, unknown>, {
    get(target, prop: string) {
      if (prop in target) return target[prop];
      return (...args: unknown[]) => calls.push({ fn: prop, args });
    },
    set(target, prop: string, value) {
      target[prop] = value;
      return true;
    },
  });
  return { ctx: ctx as unknown as CanvasRenderingContext2D, calls };
}

describe("pre-aim cell lookup", () => {
  it("maps radar pixels back to world units", () => {
    expect(worldOf(MAP, 100, 100)).toEqual({ x: -2500, y: 1500 });
  });

  it("finds the cell under a radar point, per radar level", () => {
    expect(cellAt(layer(), 100, 100, 0)?.angles[0]).toEqual([90, 0.7]);
    expect(cellAt(layer(), 100, 100, 1)?.angles[0]).toEqual([180, 1]);
    // x = -2600 is the next cell west (floor(-13) = -13 still; -2601 -> -14)
    expect(cellAt(layer(), 79.8, 100, 0)).toBeUndefined();
    expect(cellAt(layer(), 100, 0, 0)).toBeUndefined(); // y = 2000 -> cy 10
  });
});

describe("cone geometry", () => {
  it("turns a world direction into a canvas wedge of window_deg (y grows downward)", () => {
    const [north, east] = cones(MAP.cells[0], 30);
    // world 90 deg (+y, up on the radar) = canvas -90 deg
    expect(north.mid).toBeCloseTo(-Math.PI / 2);
    expect(north.end - north.start).toBeCloseTo(Math.PI / 6);
    expect(north.start).toBeCloseTo(-Math.PI / 2 - Math.PI / 12);
    expect(east.mid).toBeCloseTo(0);
    expect(north.share).toBe(0.7);
  });

  it("makes a more common angle more opaque, within bounds", () => {
    expect(coneAlpha(0.7)).toBeGreaterThan(coneAlpha(0.2));
    expect(coneAlpha(0)).toBeGreaterThan(0);
    expect(coneAlpha(1)).toBeLessThanOrEqual(0.75);
  });
});

describe("drawing the layer", () => {
  it("draws one wedge per common angle at the viewed player, with its share", () => {
    const { ctx, calls } = recorder();
    drawPreaim(ctx, makeReplay(), 1000, layer());
    const arcs = calls.filter((c) => c.fn === "arc");
    expect(arcs).toHaveLength(2);
    const [x, y, r, start, end] = arcs[0].args as number[];
    expect([x, y, r]).toEqual([100, 100, CONE_RADIUS]);
    expect(end - start).toBeCloseTo(Math.PI / 6);
    expect(calls.filter((c) => c.fn === "fillText").map((c) => c.args[0])).toEqual(["70%", "20%"]);
  });

  it("says when donk has too little data at the player's spot", () => {
    const { ctx, calls } = recorder();
    const far = makeReplay();
    far.players[0].pos = far.players[0].pos.map((p) => (p ? [900, 900, 0, 100, 0] : p));
    drawPreaim(ctx, far, 1000, layer());
    expect(calls.filter((c) => c.fn === "fillText").map((c) => c.args[0])).toEqual(["not enough donk data here"]);
  });

  it("draws nothing when off or when the player is dead", () => {
    const off = recorder();
    drawPreaim(off.ctx, makeReplay(), 1000, null);
    expect(off.calls).toEqual([]);
    const dead = recorder();
    const P = makeReplay();
    P.players[0].pos = P.players[0].pos.map(() => null);
    drawPreaim(dead.ctx, P, 1000, layer());
    expect(dead.calls).toEqual([]);
  });

  it("shows the viewed player's side", () => {
    expect(viewedSide(makeReplay())).toBe("CT");
    expect(viewedSide(undefined)).toBeUndefined();
  });
});
