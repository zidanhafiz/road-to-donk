import { describe, expect, it } from "vitest";
import { DEFAULT_SORT, type Row, filterRows, listFromParams, pageOf, sortRows, withParams, withoutFilters } from "./list";

const NOW = new Date("2026-12-17T12:00:00Z");

const row = (no: number, over: Partial<Row> = {}): Row => ({
  demo_id: `d${no}`, player: "jkowi", source: "faceit", map: "mirage", match_no: no,
  played_at: new Date(NOW.getTime() - (20 - no) * 86_400_000).toISOString(), date_source: "estimate", date_known: false,
  started_at: null, faceit_match_id: null, faceit_url: null, rounds: 24, rounds_won: 13, rounds_lost: 11, result: "win",
  kills: 20, deaths: 10, engaged: 30, xh_deg: 4, ttd_ms: 500, acc_pct: 50, duel_win_pct: 55, top_tag: null, top_tag_n: null,
  ...over,
});

const rows: Row[] = [
  row(1, { map: "nuke", result: "loss", rounds_won: 8, rounds_lost: 13, ttd_ms: 700, top_tag: "crossfire", top_tag_n: 3 }),
  row(2, { map: "dust2", ttd_ms: null, date_source: "manual", date_known: true, faceit_match_id: "1-abc-def" }),
  row(3, { map: "nuke", result: "draw", rounds_won: 12, rounds_lost: 12, ttd_ms: 400, kills: 5, deaths: 0 }),
  row(18, { map: "mirage", ttd_ms: 450, top_tag: "moving_shot", top_tag_n: 2 }),
];
const nos = (rs: Row[]) => rs.map((r) => r.match_no);

describe("listFromParams", () => {
  it("reads filters, sort and page, ignoring unknown values", () => {
    const s = listFromParams(new URLSearchParams("q=+nuke+&map=nuke&result=loss&period=30&date=estimate&sort=ttd&dir=asc&page=3"));
    expect(s).toEqual({ filters: { q: "nuke", map: "nuke", result: "loss", period: "30", date: "estimate" }, sort: { key: "ttd", dir: "asc" }, page: 3 });
    const bad = listFromParams(new URLSearchParams("result=maybe&period=5&date=x&sort=elo&page=-2&q=+"));
    expect(bad).toEqual({ filters: {}, sort: DEFAULT_SORT, page: 1 });
  });

  it("gives a column its natural first direction", () => {
    expect(listFromParams(new URLSearchParams("sort=map")).sort).toEqual({ key: "map", dir: "asc" });
    expect(listFromParams(new URLSearchParams("sort=kd")).sort).toEqual({ key: "kd", dir: "desc" });
  });
});

describe("withParams", () => {
  it("goes back to page 1 on any change but the page, and keeps other parameters", () => {
    const p = new URLSearchParams("page=3&lang=id&map=nuke");
    expect(withParams(p, { result: "win" }).toString()).toBe("lang=id&map=nuke&result=win");
    expect(withParams(p, { page: "4" }).get("page")).toBe("4");
    expect(withParams(p, { map: "" }).has("map")).toBe(false);
    expect(withoutFilters(new URLSearchParams("q=x&map=nuke&sort=kd&date=known")).toString()).toBe("sort=kd");
  });
});

describe("filterRows", () => {
  it("filters by map, result and date state", () => {
    expect(nos(filterRows(rows, { map: "nuke" }, NOW))).toEqual([1, 3]);
    expect(nos(filterRows(rows, { result: "win" }, NOW))).toEqual([2, 18]);
    expect(nos(filterRows(rows, { date: "estimate" }, NOW))).toEqual([1, 3, 18]);
    expect(nos(filterRows(rows, { date: "known" }, NOW))).toEqual([2]);
  });

  it("keeps the last N days", () => {
    expect(nos(filterRows(rows, { period: "7" }, NOW))).toEqual([18]); // the others are 17-19 days old
    expect(nos(filterRows(rows, { period: "30" }, NOW))).toEqual([1, 2, 3, 18]);
  });

  it("searches every word in map, number, ids and the translated cause of death", () => {
    const label = (t: string) => ({ crossfire: "Crossfire", moving_shot: "Shot while moving" })[t] ?? t;
    expect(nos(filterRows(rows, { q: "NUKE" }, NOW, label))).toEqual([1, 3]);
    expect(nos(filterRows(rows, { q: "#18" }, NOW, label))).toEqual([18]);
    expect(nos(filterRows(rows, { q: "1-abc" }, NOW, label))).toEqual([2]);
    expect(nos(filterRows(rows, { q: "while moving" }, NOW, label))).toEqual([18]);
    expect(nos(filterRows(rows, { q: "nuke crossfire" }, NOW, label))).toEqual([1]);
    expect(filterRows(rows, { q: "anubis" }, NOW, label)).toEqual([]);
  });
});

describe("sortRows", () => {
  it("sorts numbers both ways with missing values last", () => {
    expect(nos(sortRows(rows, { key: "ttd", dir: "asc" }))).toEqual([3, 18, 1, 2]);
    expect(nos(sortRows(rows, { key: "ttd", dir: "desc" }))).toEqual([1, 18, 3, 2]);
  });

  it("sorts text, scores, results and K/D; ties stay newest first", () => {
    expect(nos(sortRows(rows, { key: "map", dir: "asc" }))).toEqual([2, 18, 3, 1]);
    expect(nos(sortRows(rows, { key: "score", dir: "desc" }))).toEqual([18, 2, 3, 1]);
    expect(nos(sortRows(rows, { key: "result", dir: "desc" }))).toEqual([18, 2, 3, 1]);
    expect(nos(sortRows(rows, { key: "kd", dir: "desc" }))).toEqual([3, 18, 2, 1]); // 5 kills, 0 deaths = 5
    expect(nos(sortRows(rows, { key: "topTag", dir: "asc" }))).toEqual([1, 18, 3, 2]);
    expect(nos(sortRows(rows, DEFAULT_SORT))).toEqual([18, 3, 2, 1]);
  });

  it("does not change the input", () => {
    const copy = [...rows];
    sortRows(rows, { key: "map", dir: "asc" });
    expect(rows).toEqual(copy);
  });
});

describe("pageOf", () => {
  const many = Array.from({ length: 60 }, (_, i) => row(i + 1));
  it("cuts pages and clamps the page number", () => {
    expect(pageOf(many, 1)).toMatchObject({ page: 1, pages: 3, from: 1, to: 25 });
    expect(pageOf(many, 3)).toMatchObject({ page: 3, pages: 3, from: 51, to: 60 });
    expect(pageOf(many, 9).page).toBe(3);
    expect(pageOf([], 2)).toMatchObject({ page: 1, pages: 1, from: 0, to: 0, rows: [] });
  });
});
