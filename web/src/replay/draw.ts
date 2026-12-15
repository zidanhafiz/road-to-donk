// Draws one moment of a radar replay on a 2D canvas (ported from dashboard/replay_player.html).
// Every name from the demo is drawn with fillText: text on a canvas is never parsed as HTML.
import {
  RADAR,
  type Replay,
  SHOT_TICKS,
  frameStep,
  killFeed,
  posAt,
  targetSid,
  xOf,
} from "./engine";
import { FOG, type FogInfo, type FogMode, fogAt, memoryAlpha } from "./fog";

export const COLORS = {
  CT: "#257de0",
  T: "#f47230",
  ghost: "#b46cf5",
  myDeath: "#dc3c3d",
  otherDeath: "rgba(220,220,220,0.8)",
  shot: "rgba(255,235,150,0.95)",
  ghostShot: "rgba(200,140,255,0.95)",
  smoke: "rgba(210,210,210,0.55)",
} as const;

/** Translated words drawn on the canvas. */
export interface CanvasText {
  upper: string;
  lower: string;
  world: string;
  donkEnemy: string;
  donkGhost: string;
  /** reference ghost (G10c): "<name> (ghost)" and its enemy; donk's words are used without them */
  ghostOf?: (name: string) => string;
  refEnemy?: string;
}

/** How to draw a frame. fog: off when undefined or when the payload has no fog data. */
export interface DrawOptions {
  fog?: FogMode;
  /** steamid of a player to follow (?follow=): highlighted, and never hidden by the fog */
  follow?: string;
}

export const FOLLOW_COLOR = "#ffe14d";

export interface Radars {
  upper: CanvasImageSource | null;
  lower: CanvasImageSource | null;
}

const teamColor = (team: string) => (team === "CT" ? COLORS.CT : COLORS.T);

export function canvasSize(P: Replay): { width: number; height: number } {
  return { width: P.has_lower ? 2 * RADAR : RADAR, height: RADAR };
}

function drawX(ctx: CanvasRenderingContext2D, x: number, y: number, color: string, size: number) {
  ctx.strokeStyle = color;
  ctx.lineWidth = 6;
  ctx.lineCap = "round";
  ctx.beginPath();
  ctx.moveTo(x - size, y - size);
  ctx.lineTo(x + size, y + size);
  ctx.moveTo(x + size, y - size);
  ctx.lineTo(x - size, y + size);
  ctx.stroke();
}

function label(ctx: CanvasRenderingContext2D, text: string, x: number, y: number, bold: boolean) {
  ctx.font = `${bold ? "bold 24px" : "20px"} system-ui, sans-serif`;
  ctx.lineWidth = 5;
  ctx.strokeStyle = "rgba(0,0,0,0.85)";
  ctx.fillStyle = "#fff";
  ctx.textAlign = "center";
  ctx.strokeText(text, x, y);
  ctx.fillText(text, x, y);
}

function shotLine(ctx: CanvasRenderingContext2D, x: number, y: number, yawDeg: number, color: string) {
  const a = (yawDeg * Math.PI) / 180;
  ctx.strokeStyle = color;
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.moveTo(x, y);
  ctx.lineTo(x + 90 * Math.cos(a), y - 90 * Math.sin(a));
  ctx.stroke();
}

function drawGhost(ctx: CanvasRenderingContext2D, P: Replay, cur: number, text: CanvasText) {
  const G = P.ghost;
  if (!G) return;
  for (const s of G.shots) {
    if (cur - s >= 0 && cur - s < SHOT_TICKS) {
      const q = posAt(G.donk, s, G.frames, G.step, true);
      if (q) shotLine(ctx, xOf(q[0], q[4]), q[1], q[2], COLORS.ghostShot);
    }
  }
  for (const k of G.kills) if (k.t <= cur && cur - k.t < 5 * P.tick_rate) drawX(ctx, xOf(k.px, k.lvl), k.py, COLORS.ghost, 12);
  const e = posAt(G.enemy, cur, G.frames, G.step, true);
  if (e) {
    const x = xOf(e[0], e[4]);
    const y = e[1];
    ctx.setLineDash([6, 5]);
    ctx.lineWidth = 4;
    ctx.strokeStyle = teamColor(G.enemy.team);
    ctx.beginPath();
    ctx.arc(x, y, 12, 0, 2 * Math.PI);
    ctx.stroke();
    ctx.setLineDash([]);
    const ref = G.kind === "reference";
    label(ctx, ref && text.refEnemy ? text.refEnemy : text.donkEnemy, x, y + 36, false); // below: the real player's label is above
  }
  const d = posAt(G.donk, cur, G.frames, G.step, true);
  if (d) {
    const x = xOf(d[0], d[4]);
    const y = d[1];
    const a = (d[2] * Math.PI) / 180;
    ctx.globalAlpha = 0.8;
    ctx.strokeStyle = "#fff";
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x + 26 * Math.cos(a), y - 26 * Math.sin(a));
    ctx.stroke();
    ctx.fillStyle = COLORS.ghost;
    ctx.beginPath();
    ctx.arc(x, y, 14, 0, 2 * Math.PI);
    ctx.fill();
    ctx.setLineDash([5, 4]);
    ctx.lineWidth = 3;
    ctx.strokeStyle = "#fff";
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.globalAlpha = 1;
    label(ctx, G.kind === "reference" && text.ghostOf ? text.ghostOf(G.name) : text.donkGhost, x, y + 42, true);
  }
}

/** An enemy the player only remembers from the radar: a faded dashed ring with "?" at the last known position. */
function drawLastKnown(ctx: CanvasRenderingContext2D, team: string, name: string, last: NonNullable<FogInfo["last"]>, memoryS: number) {
  const x = xOf(last.px, last.lvl);
  const y = last.py;
  ctx.globalAlpha = memoryAlpha(last.ageS, memoryS);
  ctx.fillStyle = "rgba(0,0,0,0.45)";
  ctx.beginPath();
  ctx.arc(x, y, 12, 0, 2 * Math.PI);
  ctx.fill();
  ctx.setLineDash([5, 4]);
  ctx.lineWidth = 3;
  ctx.strokeStyle = teamColor(team);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.font = "bold 18px system-ui, sans-serif";
  ctx.textAlign = "center";
  ctx.fillStyle = "#fff";
  ctx.fillText("?", x, y + 6);
  label(ctx, name, x, y - 22, false);
  ctx.globalAlpha = 1;
}

/** Draw the round at tick `cur`. */
export function drawFrame(
  ctx: CanvasRenderingContext2D,
  P: Replay,
  cur: number,
  radars: Radars,
  text: CanvasText,
  opts: DrawOptions = {},
) {
  const { width: W } = canvasSize(P);
  const two = P.has_lower;
  const step = frameStep(P.frames);
  const me = targetSid(P);
  const bySid = new Map(P.players.map((p) => [p.sid, p]));
  const fog = opts.fog && P.fog ? P.fog : null;
  const mode = opts.fog;
  /** What the player knew about another player (null: fog off, a teammate or the player). */
  const known = (sid: string, at: number) => (fog ? fogAt(fog, sid, at, P.frames, P.tick_rate) : null);

  ctx.clearRect(0, 0, W, RADAR);
  if (radars.upper) ctx.drawImage(radars.upper, 0, 0, RADAR, RADAR);
  if (two && radars.lower) ctx.drawImage(radars.lower, RADAR, 0, RADAR, RADAR);
  if (two) {
    label(ctx, text.upper, RADAR / 2, 40, true);
    label(ctx, text.lower, RADAR * 1.5, 40, true);
  }

  for (const s of P.smokes) {
    if (cur >= s.start_tick && cur <= s.end_tick) {
      ctx.fillStyle = COLORS.smoke;
      ctx.beginPath();
      ctx.arc(xOf(s.px, s.lvl), s.py, P.smoke_r, 0, 2 * Math.PI);
      ctx.fill();
    }
  }
  for (const k of P.kills) {
    if (k.tick <= cur) {
      const mine = k.vs === me;
      drawX(ctx, xOf(k.px, k.lvl), k.py, mine ? COLORS.myDeath : COLORS.otherDeath, mine ? 16 : 11);
    }
  }
  for (const s of P.shots) {
    if (cur - s.tick >= 0 && cur - s.tick < SHOT_TICKS) {
      // your view: no shot lines of enemies you could not place
      const k = mode === "view" ? known(s.s, s.tick) : null;
      if (k && k.state < FOG.radar) continue;
      const p = bySid.get(s.s);
      const q = p && posAt(p, s.tick, P.frames, step);
      if (q) shotLine(ctx, xOf(q[0], q[4]), q[1], q[2], COLORS.shot);
    }
  }

  // the target player comes first in the payload and is drawn last (on top)
  for (let i = P.players.length - 1; i >= 0; i--) {
    const p = P.players[i];
    const k = p.target ? null : known(p.sid, cur);
    const followed = p.sid === opts.follow;
    if (k && mode === "view" && !followed) {
      if (k.state === FOG.unknown) continue;
      if (k.state === FOG.memory) {
        if (k.last) drawLastKnown(ctx, p.team, p.name, k.last, fog!.memory_s);
        continue;
      }
    }
    const q = posAt(p, cur, P.frames, step);
    if (!q) continue;
    const x = xOf(q[0], q[4]);
    const y = q[1];
    const a = (q[2] * Math.PI) / 180;
    // reality: an enemy the player did not know about at this moment is drawn faded, as hindsight
    const hindsight = (mode === "reality" || followed) && k?.state === FOG.unknown;
    if (hindsight) ctx.globalAlpha = 0.45;
    if (p.target) {
      // field of view at 4:3 = +-45 degrees horizontally
      ctx.fillStyle = "rgba(255,255,255,0.13)";
      ctx.strokeStyle = "rgba(255,255,255,0.35)";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.arc(x, y, 260, -a - Math.PI / 4, -a + Math.PI / 4);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
    }
    ctx.strokeStyle = "#fff";
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x + 26 * Math.cos(a), y - 26 * Math.sin(a));
    ctx.stroke();
    const r = p.target ? 15 : 11;
    ctx.fillStyle = teamColor(p.team);
    ctx.beginPath();
    ctx.arc(x, y, r, 0, 2 * Math.PI);
    ctx.fill();
    ctx.lineWidth = p.target ? 5 : 2;
    ctx.strokeStyle = p.target ? "#fff" : "rgba(0,0,0,0.6)";
    ctx.stroke();
    if (hindsight || (mode === "view" && k?.state === FOG.seen)) {
      // hindsight: dashed ring; your view: solid white ring = you see this enemy yourself
      ctx.setLineDash(hindsight ? [5, 4] : []);
      ctx.lineWidth = 2;
      ctx.strokeStyle = "#fff";
      ctx.beginPath();
      ctx.arc(x, y, r + 5, 0, 2 * Math.PI);
      ctx.stroke();
      ctx.setLineDash([]);
    }
    if (followed) {
      // the followed player: a bright double ring, drawn above the fog
      ctx.globalAlpha = 1;
      ctx.strokeStyle = FOLLOW_COLOR;
      ctx.lineWidth = 3;
      for (const rr of [r + 8, r + 13]) {
        ctx.beginPath();
        ctx.arc(x, y, rr, 0, 2 * Math.PI);
        ctx.stroke();
      }
    }
    // your view: an enemy's health is not something the player knew
    const hp = p.target || (k && mode === "view") ? "" : ` ${q[3]}`;
    label(ctx, `${p.name}${hp}`, x, y - r - (followed ? 18 : 10), p.target || followed);
    ctx.globalAlpha = 1;
  }

  drawGhost(ctx, P, cur, text);

  ctx.font = "22px system-ui, sans-serif";
  ctx.textAlign = "left";
  killFeed(P, cur).forEach((k, i) => {
    const t = `${k.a || text.world} → ${k.v}  (${k.w}${k.hs ? ", HS" : ""})`;
    const w = ctx.measureText(t).width + 24;
    const y = 70 + i * 38;
    ctx.fillStyle = k.vs === me ? "rgba(220,60,61,0.85)" : "rgba(0,0,0,0.65)";
    ctx.fillRect(W - w - 20, y - 26, w, 34);
    ctx.fillStyle = "#fff";
    ctx.fillText(t, W - w - 8, y);
  });
}
