import type { TFunction } from "i18next";
import type { Schemas } from "../api/client";
import type { Format } from "./format";

/** The numbers behind one death's tags (Python: match_report.death_facts). */
export type DeathFacts = Schemas["DeathFacts"];

/** One line about a death, in the UI language: the frontend side of match_report.note_text. */
export function deathNote(f: DeathFacts, killType: string | null | undefined, t: TFunction, fmt: Format): string {
  const notes: string[] = [];
  if (f.saw_first_s != null) notes.push(t("death.sawFirst", { s: fmt.number(f.saw_first_s, 2) }));
  else if (f.seen_first_s != null) notes.push(t("death.seenFirst", { s: fmt.number(f.seen_first_s, 2) }));
  if (f.killer_never_seen) {
    notes.push(
      f.killer_watched_s != null
        ? t("death.killerNeverSeenWatched", { s: fmt.number(f.killer_watched_s, 1) })
        : t("death.killerNeverSeen"),
    );
  } else if (f.killer_at_edge) notes.push(t("death.killerAtEdge"));
  if (f.last_shot_speed != null)
    notes.push(t("death.lastShot", { speed: fmt.number(f.last_shot_speed), weapon: f.last_shot_weapon ?? "?" }));
  if (f.crossfire_viewers != null) notes.push(t("death.crossfire", { n: f.crossfire_viewers }));
  if (f.flashed_by) notes.push(t("death.flashed", { by: t(`death.flashedBy.${f.flashed_by}`) }));
  if (f.teammates_alive != null) notes.push(t("death.notTraded", { n: f.teammates_alive }));
  if (killType && killType !== "enemy") notes.push(translated(t, `killType.${killType}`, killType));
  if (f.after_round_end) notes.push(t("death.afterRoundEnd"));
  if (notes.length === 0 && killType === "enemy") notes.push(t("death.noTag"));
  return notes.join("; ");
}

/** t() for a key built from API data; an unknown value shows as itself instead of a key path. */
export function translated(t: TFunction, key: string, fallback: string): string {
  const out = t(key as never, { defaultValue: fallback }) as string;
  return out === key ? fallback : out;
}
