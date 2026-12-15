import i18n from "i18next";
import { renderToString } from "react-dom/server";
import { initReactI18next } from "react-i18next";
import { beforeAll, describe, expect, it } from "vitest";
import { makeFormat } from "../i18n/format";
import { resources } from "../i18n/resources";
import cases from "./cases.json";
import { type ReviewItem, formatReviewParams, renderReviewItem } from "./renderReview";
import { ReviewText } from "./ReviewText";

beforeAll(async () => {
  await i18n.use(initReactI18next).init({ resources, lng: "en", interpolation: { escapeValue: false } });
});

describe("renderReviewItem", () => {
  // cases.json is written by tests/test_review_text.py from the Python renderer (review_text.render):
  // both sides must give the same text for the same item.
  it("renders like the Python side in both languages", () => {
    for (const lang of ["en", "id"] as const) {
      const t = i18n.getFixedT(lang, "review");
      const fmt = makeFormat(lang);
      const got = cases.map((c) => renderReviewItem(t, fmt, c.item as ReviewItem));
      expect(got).toEqual(cases.map((c) => c[lang]));
    }
  });

  it("formats params: grouping per language, signed points, enum values as they are", () => {
    const params = { n: 12345, delta_pp: -19, diff_pp: 4, zero_pp: 0, choice: "hold" };
    expect(formatReviewParams(params, makeFormat("en"))).toEqual({
      n: "12,345", delta_pp: "−19", diff_pp: "+4", zero_pp: "0", choice: "hold",
    });
    expect(formatReviewParams(params, makeFormat("id")).n).toBe("12.345");
  });

  it("renders a key from the API in the chosen language", () => {
    const item: ReviewItem = { key: "ref.not_enough", params: { n: 4, min_cases: 15 }, hindsight: false };
    expect(renderReviewItem(i18n.getFixedT("id", "review"), makeFormat("id"), item)).toBe(
      "Kasus serupa belum cukup (4 dari 15 yang dibutuhkan), jadi belum ada saran.",
    );
  });
});

describe("ReviewText", () => {
  const items: ReviewItem[] = [
    { key: "hindsight.killer.never", params: {}, hindsight: true },
    { key: "moment.death.change", params: { wp_before_pct: 85, wp_after_pct: 55 }, hindsight: false },
    { key: "verdict.blunder", params: {}, hindsight: false },
  ];

  it("lists the known facts first and puts hindsight in its own labelled box", () => {
    const html = renderToString(<ReviewText items={items} />);
    const death = html.indexOf("You died: win chance 85% → 55%.");
    const box = html.indexOf("<aside");
    expect(death).toBeGreaterThan(-1);
    expect(box).toBeGreaterThan(death);
    expect(html.indexOf("Your team had not seen your killer yet this round.")).toBeGreaterThan(box);
    expect(html).toContain('aria-label="Hindsight"');
  });

  it("has no hindsight box without hindsight items", () => {
    expect(renderToString(<ReviewText items={items.slice(1)} />)).not.toContain("<aside");
  });
});
