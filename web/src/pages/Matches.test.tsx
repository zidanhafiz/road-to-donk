import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import i18n from "i18next";
import { renderToString } from "react-dom/server";
import { initReactI18next } from "react-i18next";
import { MemoryRouter } from "react-router";
import { beforeAll, describe, expect, it } from "vitest";
import type { Schemas } from "../api/client";
import { keys } from "../api/queries";
import { resources } from "../i18n/resources";
import { Matches } from "./Matches";

type Row = Schemas["MatchRow"];

const row = (no: number, map: string, over: Partial<Row> = {}): Row => ({
  demo_id: `demo${no}`, player: "jkowi", source: "faceit", map, match_no: no, played_at: "2026-12-14T12:00:00+00:00",
  date_source: "estimate", date_known: false, started_at: null, faceit_match_id: null, faceit_url: null, rounds: 24,
  rounds_won: 13, rounds_lost: 11, result: "win", kills: 20, deaths: 15, engaged: 30, xh_deg: 4, ttd_ms: 500 + no,
  acc_pct: 50, duel_win_pct: 55, top_tag: null, top_tag_n: null, ...over,
});

const matches = Array.from({ length: 30 }, (_, i) => row(i + 1, i % 3 ? "mirage" : "nuke", i === 0 ? { result: "loss" } : {}));

function render(url: string) {
  const qc = new QueryClient();
  qc.setQueryData(keys.matches(), { player: "jkowi", matches: [...matches].reverse(), recent: null });
  return renderToString(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[url]}>
        <Matches />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

/** The match numbers in the table, in order (each row links to /match/demo<no>). */
const shown = (html: string) => [...html.matchAll(/href="\/match\/demo(\d+)"/g)].map((m) => Number(m[1]));

beforeAll(async () => {
  await i18n.use(initReactI18next).init({ resources, lng: "en", interpolation: { escapeValue: false } });
});

describe("Matches list", () => {
  it("shows the first page, newest first", () => {
    const html = render("/");
    expect(shown(html)).toEqual(Array.from({ length: 25 }, (_, i) => 30 - i));
    expect(html).toContain("1–25 of 30");
  });

  it("applies filters from the URL and counts what they keep", () => {
    const html = render("/?map=nuke&result=loss");
    expect(shown(html)).toEqual([1]);
    expect(html).toContain("1 of 30");
    expect(html).toContain("Clear filters");
  });

  it("sorts from the URL and marks the sorted column", () => {
    const html = render("/?sort=ttd&dir=asc");
    expect(shown(html).slice(0, 3)).toEqual([1, 2, 3]);
    expect(html).toContain('aria-sort="ascending"');
  });

  it("opens a later page", () => {
    expect(shown(render("/?page=2"))).toEqual([5, 4, 3, 2, 1]);
  });

  it("says when nothing fits", () => {
    const html = render("/?q=anubis");
    expect(shown(html)).toEqual([]);
    expect(html).toContain("No match fits these filters.");
  });
});
