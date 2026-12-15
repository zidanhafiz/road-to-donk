// Texts of the Game Review built from stable keys and numbers (the API sends no prose).
import type { TFunction } from "i18next";
import { translated } from "../i18n/deathNote";
import { type EvalStep, displayPct, mmss } from "./model";

/** Hover text of one eval bar step: time, event, players alive, rounded win chance, and the table cell behind it. */
export function stepTip(t: TFunction, step: EvalStep): string {
  const head = t("gameReview.stepTip", {
    time: mmss(step.clock_s),
    event: translated(t, `gameReview.event.${step.event}`, step.event),
    own: step.alive_own,
    enemy: step.alive_enemy,
    pct: displayPct(step.wp),
  });
  const cell =
    step.wp_n == null
      ? t("gameReview.cellDecided")
      : step.wp_level > 0
        ? t("gameReview.cellCoarse", { n: step.wp_n, level: step.wp_level })
        : t("gameReview.cell", { n: step.wp_n });
  return `${head} · ${cell}`;
}
