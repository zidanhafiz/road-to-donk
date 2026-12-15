import s from "./ui.module.css";

/** Shared class names (tables, buttons, captions) for pages that render their own markup. */
export { s as ui };

export type Tone = "better" | "worse";

export const cx = (...names: (string | false | null | undefined)[]) => names.filter(Boolean).join(" ");

/** Radar art of a map: awpy names start with de_ (match rows carry "nuke", the replay "de_nuke"). */
export const mapArt = (map: string) => `/api/maps/${encodeURIComponent(map.startsWith("de_") ? map : `de_${map}`)}/radar.png`;

/**
 * Better or worse than a reference (donk), or nothing when either number is missing or equal.
 * `lowerIsBetter` for times and angles.
 */
export function compare(v: number | null | undefined, ref: number | null | undefined, lowerIsBetter: boolean): Tone | undefined {
  if (v == null || ref == null || v === ref) return undefined;
  return (lowerIsBetter ? v < ref : v > ref) ? "better" : "worse";
}

export const toneClass = (tone: Tone | undefined) => (tone === "better" ? s.good : tone === "worse" ? s.bad : undefined);
