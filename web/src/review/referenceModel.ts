// G5 references in the review (Phase 7 G9b / G10c), without UI: which case belongs to a moment, how its
// text items are grouped in the coaching card, the compact chip, ghost examples and their URLs.
import type { TFunction } from "i18next";
import { createContext } from "react";
import type { Schemas } from "../api/client";
import { JUMP_BEFORE_S, type Moment } from "./model";
import type { ReviewItem } from "./renderReview";

export type RefCase = Schemas["RefCase"];
export type RefExample = Schemas["RefExample"];
export type RefChoiceRow = Schemas["RefChoiceRow"];
export type DeathReference = Schemas["DeathReference"];
export type RefStatus = RefCase["suggestion"]["status"];

/** The reference case of a moment: only deaths have one (same tick as the death). */
export function caseForMoment(cases: readonly RefCase[] | undefined, m: Pick<Moment, "type" | "tick">): RefCase | undefined {
  if (m.type !== "death" || !cases) return undefined;
  return cases.find((c) => c.death_tick === m.tick);
}

/** The text items of a case, grouped as the coaching card shows them (choice rows become a table). */
export interface CaseText {
  /** what you did, and what the team radar showed you then (known facts) */
  you: ReviewItem[];
  /** how many similar cases and from where (level; L3 = every map) */
  similar: ReviewItem[];
  /** "not enough similar cases" (no table then) */
  notEnough: ReviewItem[];
  /** what usually worked, or why nothing clearly did */
  suggestion: ReviewItem[];
  /** similar spots without a fight: context, never a suggestion */
  avoidance: ReviewItem[];
  caveat: ReviewItem[];
  hindsight: ReviewItem[];
}

export function groupCaseItems(items: readonly ReviewItem[]): CaseText {
  const out: CaseText = { you: [], similar: [], notEnough: [], suggestion: [], avoidance: [], caveat: [], hindsight: [] };
  for (const i of items) {
    const k = i.key;
    if (i.hindsight) out.hindsight.push(i);
    else if (k === "ref.you_did" || k.startsWith("ref.killer_radar.") || k.startsWith("ref.radar.")) out.you.push(i);
    else if (k === "ref.similar" || k === "ref.level_l3") out.similar.push(i);
    else if (k === "ref.not_enough") out.notEnough.push(i);
    else if (k.startsWith("ref.suggest.") || k.startsWith("ref.no_clear.")) out.suggestion.push(i);
    else if (k.startsWith("ref.avoidance.")) out.avoidance.push(i);
    else if (k === "ref.caveat") out.caveat.push(i);
    // ref.choice_row.*: shown as the table (RefChoiceRow), not as sentences
  }
  return out;
}

/** Signed whole percentage points of a mean win probability change (review_text.pp: halves up). */
export const ppOf = (frac: number): number => Math.floor(frac * 100 + 0.5);

/** "+21", "−5", "0" (U+2212 like the review texts). */
export const signedPp = (pp: number): string => (pp > 0 ? `+${pp}` : pp < 0 ? `−${-pp}` : "0");

/** Whole percent of a share or rate, halves up. */
export const pctOf = (frac: number): number => Math.min(100, Math.max(0, Math.floor(frac * 100 + 0.5)));

/** The compact reference of one death (moments panel chip): the suggested choice and its margin, else the status. */
export interface RefChip {
  status: RefStatus;
  best?: RefCase["suggestion"]["best"];
  pp?: number;
}

export function chipOf(s: Pick<RefCase["suggestion"], "status" | "best" | "diff">): RefChip {
  if (s.status === "suggest" && s.best && s.diff != null) return { status: "suggest", best: s.best, pp: ppOf(s.diff) };
  return { status: s.status };
}

/** An example can be played as a ghost only on the match's own map (an L3 example can be another map). */
export const ghostable = (e: Pick<RefExample, "map">, map: string): boolean => e.map === map.replace(/^de_/, "");

/** Examples in the order they are offered: donk first, then the API order. Index = the API's example number - 1. */
export function orderedExamples<E extends Pick<RefExample, "is_donk">>(examples: readonly E[]): { e: E; n: number }[] {
  const all = examples.map((e, i) => ({ e, n: i + 1 }));
  return [...all.filter((x) => x.e.is_donk), ...all.filter((x) => !x.e.is_donk)];
}

/** Who an example is, before its name is known (the ghost payload names them): donk, a pro, a FACEIT player. */
export function exampleWho(t: TFunction, e: Pick<RefExample, "is_donk" | "source">): string {
  return e.is_donk ? "donk" : t(e.source === "pro" ? "references.whoPro" : "references.whoFaceit");
}

/** Where the replay starts for a decision point (and its ghost): JUMP_BEFORE_S before it, like every jump. */
export const decisionStart = (decisionTick: number, tickRate: number): number => Math.round(decisionTick - JUMP_BEFORE_S * tickRate);

/** Replay URL params of a reference ghost: ?ref=<death tick>&ex=<example number>. */
export interface RefGhostParam {
  death: number;
  ex: number;
}

const intParam = (v: string | null) => (v != null && /^\d+$/.test(v) ? Number(v) : undefined);

export function parseRefGhost(search: URLSearchParams): RefGhostParam | undefined {
  const death = intParam(search.get("ref"));
  if (death == null) return undefined;
  return { death, ex: Math.max(1, intParam(search.get("ex")) ?? 1) };
}

/** ?follow=<steamid>: open the replay focused on this player (drawn highlighted, never hidden by the fog). */
export function parseFollow(search: URLSearchParams): string | undefined {
  const v = search.get("follow");
  return v && /^\d+$/.test(v) ? v : undefined;
}

/**
 * What the replay page shares with the coaching card and the moments panel: the match's references,
 * and how to play an example as a ghost. Without a provider (OBS) the cards show no references.
 */
export interface ReferencesState {
  cases?: RefCase[];
  /** map of the match (without de_) */
  map?: string;
  loading: boolean;
  error?: string;
  /** the reference ghost being played, if any */
  active?: RefGhostParam;
  /** play example `n` (the API's number) of a case as the ghost; undefined: no ghost buttons */
  onGhost?: (c: RefCase, n: number) => void;
}

export const ReferencesContext = createContext<ReferencesState | null>(null);
