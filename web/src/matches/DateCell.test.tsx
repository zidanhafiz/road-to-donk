import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import i18n from "i18next";
import { renderToString } from "react-dom/server";
import { initReactI18next } from "react-i18next";
import { beforeAll, describe, expect, it } from "vitest";
import type { Schemas } from "../api/client";
import { resources } from "../i18n/resources";
import { DateCell } from "./DateCell";

const LATE = "2026-12-14T17:30:00+00:00"; // already 15 Dec in WIB

const row = (over: Partial<Schemas["MatchRow"]>): Schemas["MatchRow"] => ({
  demo_id: "abc", player: "jkowi", source: "faceit", map: "nuke", match_no: 4, played_at: LATE, date_source: "estimate",
  date_known: false, started_at: null, faceit_match_id: null, faceit_url: null, rounds: 24, rounds_won: 13, rounds_lost: 11,
  result: "win", kills: 20, deaths: 15, engaged: 30, xh_deg: 4, ttd_ms: 500, acc_pct: 50, duel_win_pct: 55, top_tag: null,
  top_tag_n: null, ...over,
});

const html = (r: Schemas["MatchRow"]) =>
  renderToString(
    <QueryClientProvider client={new QueryClient()}>
      <table>
        <tbody>
          <tr>
            <DateCell row={r} />
          </tr>
        </tbody>
      </table>
    </QueryClientProvider>,
  );

beforeAll(async () => {
  await i18n.use(initReactI18next).init({ resources, lng: "en", interpolation: { escapeValue: false } });
});

describe("DateCell", () => {
  const local = new Intl.DateTimeFormat("en-US", { dateStyle: "medium" }).format(new Date(LATE));

  it("marks an estimated date and offers to enter the real time", () => {
    const out = html(row({}));
    expect(out).toContain(`~<!-- -->${local}`);
    expect(out).toContain("estimated: demo download time");
    expect(out).toContain('aria-label="Enter the start time of match 4"');
  });

  it("shows an entered date without the estimate mark", () => {
    const out = html(row({ date_source: "manual", date_known: true }));
    expect(out).not.toContain("~");
    expect(out).toContain(local);
    expect(out).toContain("entered by you");
  });
});
