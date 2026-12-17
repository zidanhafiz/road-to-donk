import { describe, expect, it } from "vitest";
import { makeFormat } from "../i18n/format";
import {
  dateTime,
  deathTags,
  eloPoints,
  matchLabel,
  metricPoints,
  metricValue,
  pickTag,
  progressMetric,
  tagPoints,
  type DonkReference,
  type ProgressRow,
} from "./progress";

const en = makeFormat("en");
const id = makeFormat("id");

function row(over: Partial<ProgressRow>): ProgressRow {
  return {
    demo_id: "d", match_no: 1, played_at: "2026-12-14T12:00:00+00:00", date_known: true, map: "mirage", rounds_won: 13, rounds_lost: 9,
    result: "win", ttd_ms: 500, acc_pct: 60, xh_deg: 3.2, duel_win_pct: 40, kd: 1.1,
    death_tag_pct: { lost_first_sight: 5, moving_shot: 10 }, ...over,
  };
}

describe("progress series", () => {
  it("sorts by match number and drops matches without a value, as the Streamlit page", () => {
    const rows = [row({ match_no: 3, ttd_ms: 400 }), row({ match_no: 1, ttd_ms: 600 }), row({ match_no: 2, ttd_ms: null })];
    const pts = metricPoints(rows, progressMetric("ttd"), en);
    expect(pts.map((p) => [p.x, p.v])).toEqual([[1, 600], [3, 400]]);
  });

  it("labels a point with match, date (~ when estimated), map and score", () => {
    expect(matchLabel(en, row({ match_no: 4, played_at: "2026-12-15T12:00:00+00:00", date_known: false, map: "dust2", rounds_won: 13, rounds_lost: 5 })))
      .toBe("#4 · ~Dec 15, 2026 · dust2 · 13-5");
    expect(matchLabel(id, row({}))).toBe("#1 · 14 Des 2026 · mirage · 13-9");
  });

  it("reads the death tag share per match; a match without deaths has no point", () => {
    const rows = [row({ match_no: 1 }), row({ match_no: 2, death_tag_pct: { lost_first_sight: null, moving_shot: null } })];
    expect(tagPoints(rows, "moving_shot", en).map((p) => p.v)).toEqual([10]);
  });

  it("falls back to the first metric and the first tag for unknown URL values", () => {
    expect(progressMetric("nope").id).toBe("ttd");
    expect(progressMetric("kd").column).toBe("kd");
    expect(pickTag(["a", "b"], "b")).toBe("b");
    expect(pickTag(["a", "b"], "zzz")).toBe("a");
    expect(pickTag([], null)).toBeUndefined();
  });

  it("keeps the API order of death tags", () => {
    const donk = { death_tag_pct: { lost_first_sight: 7, moving_shot: 6, flashed: 8 } } as unknown as DonkReference;
    expect(deathTags([row({})], donk)).toEqual(["lost_first_sight", "moving_shot", "flashed"]);
    expect(deathTags([row({})], null)).toEqual(["lost_first_sight", "moving_shot"]);
  });

  it("formats each metric with its unit and digits per locale", () => {
    expect(metricValue(en, "ttd", 406.4)).toBe("406 ms");
    expect(metricValue(en, "accuracy", 83.4)).toBe("83%");
    expect(metricValue(id, "crosshair", 2.55)).toBe("2,6°");
    expect(metricValue(id, "kd", 1.5)).toBe("1,50");
    expect(metricValue(en, "tag", 62.5)).toBe("62%"); // half-even, like Python
  });
});

describe("Elo history", () => {
  it("keeps snapshots with an Elo, oldest first", () => {
    const pts = eloPoints([
      { at: "2026-12-15T10:00:00+00:00", elo: 1100, level: 4 },
      { at: "2026-12-14T10:00:00+00:00", elo: 1050, level: 4 },
      { at: "2026-12-16T10:00:00+00:00", elo: null, level: null },
      { at: "not a date", elo: 1, level: 1 },
    ]);
    expect(pts.map((p) => p.elo)).toEqual([1050, 1100]);
    expect(pts[0].t).toBe(Date.parse("2026-12-14T10:00:00Z"));
  });

  it("shows date and time in the UI language", () => {
    expect(dateTime(en, "2026-12-15T10:00:00+00:00")).toMatch(/Dec 1[56], 2026/);
    expect(dateTime(id, "2026-12-15T10:00:00+00:00")).toMatch(/Des 2026/);
    expect(dateTime(en, "garbage")).toBe("garbage");
  });
});
