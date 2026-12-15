// Labels for the ghost donk picker (frontend side of ghost.fmt_situation / ghost.fmt_util).
import type { TFunction } from "i18next";
import type { Schemas } from "../api/client";
import { translated } from "../i18n/deathNote";
import type { Format } from "../i18n/format";
import { exampleWho, ppOf, signedPp } from "../review/referenceModel";

export type GhostOption = Schemas["GhostOption"];

/** "team $4,300, post-plant": the team's own buy and the bomb state. */
export function situation(t: TFunction, fmt: Format, equip: number | null | undefined, bomb: number | null | undefined): string {
  const team = equip == null ? t("ghost.teamUnknown") : t("ghost.team", { equip: fmt.money(equip) });
  return bomb ? `${team}, ${t("ghost.postPlant")}` : team;
}

const UTIL_LETTERS = [
  ["util_smoke", "S"],
  ["util_flash", "F"],
  ["util_he", "H"],
  ["util_fire", "M"],
] as const;

/** Grenades carried, e.g. "util S F2 M" (smoke, 2 flashes, molotov), or "no util". prefix "ghost_" for donk's. */
export function util(t: TFunction, row: GhostOption, prefix: "" | "ghost_" = ""): string {
  const parts = UTIL_LETTERS.flatMap(([k, letter]) => {
    const n = (row[`${prefix}${k}` as keyof GhostOption] as number | null) ?? 0;
    return n > 0 ? [`${letter}${n > 1 ? n : ""}`] : [];
  });
  return parts.length ? t("ghost.util", { list: parts.join(" ") }) : t("ghost.noUtil");
}

const duel = (t: TFunction, outcome: string) => translated(t, `duel.${outcome}`, outcome);

/** One of the player's engagements, described by its situation (rank-1 row of the group). */
export function engagementLabel(t: TFunction, fmt: Format, r: GhostOption): string {
  return t("replay.engagement", {
    time: fmt.number(r.round_time),
    from: r.p_place || "?",
    at: r.e_place || "?",
    alive: `${r.mates_alive}v${r.enemies_alive}`,
    weapon: r.weapon_class,
    situation: situation(t, fmt, r.team_equip, r.bomb_planted),
    util: util(t, r),
    outcome: duel(t, r.outcome),
  });
}

/** One of the nearest donk engagements for it. */
export function ghostOptionLabel(t: TFunction, fmt: Format, r: GhostOption): string {
  return t("replay.ghostOption", {
    rank: r.rank,
    outcome: duel(t, r.ghost_outcome),
    distance: fmt.number(r.distance, 1),
    situation: situation(t, fmt, r.ghost_team_equip, r.ghost_bomb_planted),
    util: util(t, r, "ghost_"),
  });
}

/** Ghost options grouped per engagement (query), in the API's order. */
export function groupByEngagement(rows: GhostOption[]): { query: string; first: GhostOption; options: GhostOption[] }[] {
  const groups = new Map<string, GhostOption[]>();
  for (const r of rows) groups.set(r.query_id, [...(groups.get(r.query_id) ?? []), r]);
  return [...groups].map(([query, options]) => {
    const sorted = options.toSorted((a, b) => a.rank - b.rank);
    return { query, first: sorted[0], options: sorted };
  });
}

type ReplayGhost = Schemas["ReplayGhost"];

/** The line under the radar about the ghost being played: where it comes from and how it is synced. */
export function ghostInfo(t: TFunction, fmt: Format, G: ReplayGhost): string {
  if (G.kind === "reference") {
    return t("references.ghostInfo", {
      name: G.name,
      who: exampleWho(t, G),
      demo: G.demo_id,
      round: G.round,
      choice: translated(t, `review:enum.choice.${G.choice ?? G.outcome}`, G.choice ?? G.outcome),
      pp: G.wp_delta == null ? "?" : signedPp(ppOf(G.wp_delta)),
      distance: fmt.number(G.distance, 2),
    });
  }
  return t("replay.ghostInfo", {
    who: translated(t, `group.donk ${G.source === "pro" ? "pro" : "FACEIT"}`, G.source),
    demo: G.demo_id,
    round: G.round,
    outcome: duel(t, G.outcome),
    distance: fmt.number(G.distance, 2),
  });
}

/** The legend entry of the ghost (its marks differ: engagement ghost vs reference example). */
export const ghostLegend = (t: TFunction, G: ReplayGhost): string =>
  G.kind === "reference" ? t("references.legendGhost") : t("replay.legendGhost");
