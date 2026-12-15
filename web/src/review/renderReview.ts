import type { TFunction } from "i18next";
import type { Format } from "../i18n/format";

/**
 * One review text from the API (Python: review_text.py): a template key of the `review` namespace,
 * its params, and whether it is hindsight (a fact the player did not have at that moment).
 *
 * Params are whole numbers or enum values. Rendering rules (same as review_text.render):
 * - numbers get the UI language's digit grouping (1,234 / 1.234);
 * - names ending in `_pp` are signed percentage points: "+4", "−19" (U+2212), "0";
 * - strings are enum values; the template shows their words with $t(enum.<group>.{{param}}).
 */
export type ReviewParam = number | string;
export interface ReviewItem {
  key: string;
  params: Record<string, ReviewParam>;
  hindsight: boolean;
}

export const REVIEW_NS = "review";
const MINUS = "−";

/** Params as the template shows them (see ReviewItem). */
export function formatReviewParams(params: Record<string, ReviewParam>, fmt: Format): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [name, v] of Object.entries(params)) {
    if (typeof v === "string") {
      out[name] = v;
      continue;
    }
    const abs = fmt.number(Math.abs(v));
    if (name.endsWith("_pp")) out[name] = v === 0 ? abs : `${v > 0 ? "+" : MINUS}${abs}`;
    else out[name] = v < 0 ? `${MINUS}${abs}` : abs;
  }
  return out;
}

/** The text of one item; `t` of the review namespace (useTranslation("review"), getFixedT(lang, "review")).
 * The key comes from the API, so it is not a typed key; an unknown key renders as the key itself. */
export function renderReviewItem(t: TFunction<typeof REVIEW_NS>, fmt: Format, item: ReviewItem): string {
  return String(t(item.key as never, formatReviewParams(item.params, fmt) as never));
}
