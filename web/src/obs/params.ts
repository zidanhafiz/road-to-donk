// URL options of the OBS browser-source views. Everything is read from the query string, so the URL in
// the OBS source settings fully describes what is shown. Unknown or malformed values fall back to defaults.

export type Player = "donk" | "jkowi";

const isPlayer = (v: string | null): v is Player => v === "donk" || v === "jkowi";

/** "1", "true", "yes", "on" (any case) switch an option on; anything else, or absence, is off. */
export function flag(v: string | null | undefined): boolean {
  return v != null && /^(1|true|yes|on)$/i.test(v.trim());
}

/** A tick or round number: digits only (no sign, no decimals), else undefined. */
export function intParam(v: string | null | undefined): number | undefined {
  return v != null && /^\d+$/.test(v.trim()) ? Number(v.trim()) : undefined;
}

export const MIN_SPEED = 0.1;
export const MAX_SPEED = 8;

/** Playback speed (1 = real time), clamped to [MIN_SPEED, MAX_SPEED]; 1 when missing or not a positive number. */
export function speedParam(v: string | null | undefined): number {
  const n = v == null || v.trim() === "" ? Number.NaN : Number(v);
  if (!Number.isFinite(n) || n <= 0) return 1;
  return Math.min(MAX_SPEED, Math.max(MIN_SPEED, n));
}

/** ?transparent=1: no page background, for an overlay on top of the game or camera. */
export const isTransparent = (search: URLSearchParams) => flag(search.get("transparent"));

/** ?fog=: "reality" or "view" (any case); anything else is off. */
export function fogParam(v: string | null | undefined): "reality" | "view" | undefined {
  const f = v?.trim().toLowerCase();
  return f === "reality" || f === "view" ? f : undefined;
}

export interface ReplayOptions {
  /** whose replay; undefined = the API's default player */
  player?: Player;
  /** ghost donk: engagement query id and which of the nearest situations (1-based) */
  ghost?: string;
  rank: number;
  /** start tick without a ghost (as on /replay) */
  t?: number;
  autoplay: boolean;
  speed: number;
  loop: boolean;
  /** clip: first and last tick to play (clamped to the round later) */
  from?: number;
  to?: number;
  /** fog of war: "reality" (hindsight marked) or "view" (only what the player knew); off when missing */
  fog?: "reality" | "view";
  /** Game Review, each only when asked for (unlike /replay): eval bar, moment marks, coaching mode */
  evalBar: boolean;
  moments: boolean;
  coach: boolean;
}

/**
 * Options of /obs/replay/:demo/:round. The same picks as /replay (?player=&ghost=&rank=&t=) plus
 * ?autoplay=1, ?speed=, ?loop=1, ?from=, ?to= (ticks), ?fog=reality|view, and the Game Review parts,
 * off unless asked for: ?eval=1 (eval bar), ?moments=1 (moment marks), ?coach=1 (coaching mode).
 */
export function parseReplayOptions(search: URLSearchParams): ReplayOptions {
  const player = search.get("player");
  const ghost = search.get("ghost")?.trim();
  return {
    player: isPlayer(player) ? player : undefined,
    ghost: ghost ? ghost : undefined,
    rank: Math.max(1, intParam(search.get("rank")) ?? 1),
    t: intParam(search.get("t")),
    autoplay: flag(search.get("autoplay")),
    speed: speedParam(search.get("speed")),
    loop: flag(search.get("loop")),
    from: intParam(search.get("from")),
    to: intParam(search.get("to")),
    fog: fogParam(search.get("fog")),
    evalBar: flag(search.get("eval")),
    moments: flag(search.get("moments")),
    coach: flag(search.get("coach")),
  };
}

/** Player of /obs/match-card/:demo (?player=); undefined = the API's default player. */
export function parsePlayer(search: URLSearchParams): Player | undefined {
  const p = search.get("player");
  return isPlayer(p) ? p : undefined;
}
