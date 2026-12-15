// Pre-aim layer, "donk's eyes" (Phase 7 G6): at the viewed player's current cell, the directions donk
// commonly aims in from there while not in a fight, drawn as translucent wedges (opacity = share of his
// time). Data: GET /api/preaim/{map}?side= (cells in world units plus the radar transform).
// Self-contained: the replay calls drawPreaim after drawFrame; nothing here changes other layers.
import type { Schemas } from "../api/client";
import { COLORS } from "./draw";
import { type Replay, frameStep, posAt, xOf } from "./engine";

export type PreaimMap = Schemas["PreaimMap"];
export type PreaimCell = Schemas["PreaimCell"];

/** A loaded map ready for drawing: cells by key, plus the words drawn on the canvas. */
export interface PreaimLayer {
  map: PreaimMap;
  cells: Map<string, PreaimCell>;
  /** shown at the player when the cell has too little donk data */
  noData: string;
}

/** What the replay player gets from the page: the layer (null while loading or off) and its toggle. */
export interface PreaimProps {
  layer: PreaimLayer | null;
  on: boolean;
  onToggle: () => void;
  /** the toggle is disabled while the map's data has not loaded or failed */
  available: boolean;
}

/** One wedge to draw: canvas angles (radians, clockwise from +x as the canvas draws, y down). */
export interface Cone {
  start: number;
  end: number;
  /** centre direction on the canvas (radians) */
  mid: number;
  share: number;
  alpha: number;
}

/** Wedge length on the 1024 px radar. */
export const CONE_RADIUS = 170;

const key = (layer: number, cx: number, cy: number) => `${layer}:${cx}:${cy}`;

export function makeLayer(map: PreaimMap, noData: string): PreaimLayer {
  return { map, cells: new Map(map.cells.map((c) => [key(c.layer, c.cx, c.cy), c])), noData };
}

/** World x, y of a radar point (inverse of px = (x - pos_x) / scale, py = (pos_y - y) / scale). */
export function worldOf(m: PreaimMap, px: number, py: number): { x: number; y: number } {
  return { x: px * m.scale + m.pos_x, y: m.pos_y - py * m.scale };
}

/** The cell under a radar point on level `lvl` (0 upper, 1 lower); undefined when donk has too little data there. */
export function cellAt(layer: PreaimLayer, px: number, py: number, lvl: number): PreaimCell | undefined {
  const { x, y } = worldOf(layer.map, px, py);
  const u = layer.map.cell_units;
  return layer.cells.get(key(lvl ? 1 : 0, Math.floor(x / u), Math.floor(y / u)));
}

/** Opacity of a wedge: faint for a rare angle, strong for the angle donk holds most of the time. */
export const coneAlpha = (share: number) => Math.min(0.75, 0.12 + 0.6 * Math.max(0, share));

/**
 * Wedges of one cell. A world direction of `deg` degrees (yaw: 0 = +x, 90 = +y = up on the radar) is the
 * canvas angle -deg, as for the player's own field of view in drawFrame.
 */
export function cones(cell: PreaimCell, windowDeg: number): Cone[] {
  const half = ((windowDeg / 2) * Math.PI) / 180;
  return cell.angles.map(([deg, share]) => {
    const mid = (-deg * Math.PI) / 180;
    return { start: mid - half, end: mid + half, mid, share, alpha: coneAlpha(share) };
  });
}

/** Draw the layer at the target player's position at tick `cur` (nothing when off, dead or not loaded). */
export function drawPreaim(ctx: CanvasRenderingContext2D, P: Replay, cur: number, layer: PreaimLayer | null | undefined) {
  if (!layer) return;
  const me = P.players.find((p) => p.target);
  const q = me && posAt(me, cur, P.frames, frameStep(P.frames));
  if (!q) return;
  const x = xOf(q[0], q[4]);
  const y = q[1];
  const cell = cellAt(layer, q[0], q[1], q[4]);
  ctx.save();
  if (!cell) {
    ctx.setLineDash([6, 5]);
    ctx.lineWidth = 2;
    ctx.strokeStyle = COLORS.ghost;
    ctx.beginPath();
    ctx.arc(x, y, 34, 0, 2 * Math.PI);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.font = "18px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.lineWidth = 4;
    ctx.strokeStyle = "rgba(0,0,0,0.85)";
    ctx.fillStyle = "#e6d2ff";
    ctx.strokeText(layer.noData, x, y + 56);
    ctx.fillText(layer.noData, x, y + 56);
    ctx.restore();
    return;
  }
  for (const c of cones(cell, layer.map.window_deg)) {
    ctx.globalAlpha = c.alpha;
    ctx.fillStyle = COLORS.ghost;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.arc(x, y, CONE_RADIUS, c.start, c.end);
    ctx.closePath();
    ctx.fill();
    ctx.globalAlpha = Math.min(1, c.alpha + 0.25);
    ctx.lineWidth = 2;
    ctx.strokeStyle = "#e6d2ff";
    ctx.stroke();
    // share of donk's time at the wedge's tip (a number: no translation needed)
    ctx.globalAlpha = 1;
    const tx = x + (CONE_RADIUS + 22) * Math.cos(c.mid);
    const ty = y + (CONE_RADIUS + 22) * Math.sin(c.mid) + 7;
    ctx.font = "bold 20px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.lineWidth = 4;
    ctx.strokeStyle = "rgba(0,0,0,0.85)";
    ctx.fillStyle = "#e6d2ff";
    const label = `${Math.round(c.share * 100)}%`;
    ctx.strokeText(label, tx, ty);
    ctx.fillText(label, tx, ty);
  }
  ctx.restore();
}
