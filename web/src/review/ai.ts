import type { TFunction } from "i18next";
import { ApiError, type Schemas } from "../api/client";
import type { Format } from "../i18n/format";

/** Optional AI on the Game Review (Phase 7 G8): what to show, from the AI mode and the API state. */

export type AiMode = Schemas["AiSettingsState"]["mode"];
export type AiFeature = Exclude<AiMode, "off">;
/** Levels in order: each allows everything below it (the API rule, settings.allows). */
export const AI_MODES: readonly AiMode[] = ["off", "match_summary", "round_on_demand"];

export const allows = (mode: AiMode, feature: AiFeature): boolean => AI_MODES.indexOf(mode) >= AI_MODES.indexOf(feature);

/**
 * off     the AI is off: only a hint that it exists
 * locked  the mode is on but does not allow this feature (round explanations under match_summary)
 * result  a cached result: shown without a new call
 * noKey   no API key: nothing can be generated
 * offer   a button with the estimated cost (then the confirmation)
 */
export type AiView = "off" | "locked" | "result" | "noKey" | "offer";

export function aiView(mode: AiMode, feature: AiFeature, state?: { available: boolean; result: unknown } | null): AiView {
  if (mode === "off") return "off";
  if (!allows(mode, feature)) return "locked";
  if (state?.result) return "result";
  if (state && !state.available) return "noKey";
  return "offer";
}

/** An estimated price in US dollars: "$0.043" / "$0,043"; small amounts keep 4 decimals. */
/** A hindsight line without the "(hindsight)" tag the model used to add: the page labels the block already. */
export const hindsightLine = (line: string): string => line.replace(/\s*\(hindsight\)(?=\.?\s*$)/i, "").trim();

export const usd = (v: number, fmt: Format): string => `$${fmt.number(v, v < 0.01 ? 4 : 3)}`;

/** A failed paid request in words. */
export function aiError(error: unknown, t: TFunction): string {
  if (error instanceof ApiError) {
    if (error.status === 409 && error.message.includes("LLM_API_KEY")) return t("aiReview.errNoKey");
    if (error.status === 409) return t("aiReview.errBusy");
    if (error.status === 403) return t("aiReview.errOff");
    if (error.status === 502) return t("aiReview.errApi", { detail: error.message });
    return t("aiReview.errOther", { status: error.status, detail: error.message });
  }
  return t("aiReview.errOther", { status: "-", detail: error instanceof Error ? error.message : String(error) });
}

/** The two steps of a paid button: the button, then the confirmation that repeats the cost. */
export type PaidStep = "idle" | "asking";
export type PaidEvent = "ask" | "cancel" | "confirm";

/** Next step, and whether to make the paid call: only "confirm" from the confirmation step runs it. */
export function paidStep(step: PaidStep, event: PaidEvent): { step: PaidStep; run: boolean } {
  if (event === "ask") return { step: "asking", run: false };
  if (event === "confirm" && step === "asking") return { step: "idle", run: true };
  return { step: "idle", run: false };
}
