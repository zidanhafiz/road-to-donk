import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import i18n from "i18next";
import type { ReactNode } from "react";
import { renderToString } from "react-dom/server";
import { initReactI18next } from "react-i18next";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeAll, describe, expect, it } from "vitest";
import type { Schemas } from "../../api/client";
import { keys } from "../../api/queries";
import { resources } from "../../i18n/resources";
import { progressContent } from "../../obs/views";
import { eloPoints } from "../../stats/progress";
import { ObsProgress } from "./ObsProgress";
import { DeathTable, ObsVsDonk } from "./ObsVsDonk";

beforeAll(async () => {
  await i18n.use(initReactI18next).init({ resources, lng: "en", interpolation: { escapeValue: false } });
});

const row = (no: number, ttd: number | null): Schemas["ProgressRow"] => ({
  demo_id: `d${no}`,
  match_no: no,
  played_at: "2026-12-14T12:00:00+00:00",
  date_known: true,
  map: "nuke",
  rounds_won: 13,
  rounds_lost: 9,
  result: "win",
  ttd_ms: ttd,
  acc_pct: 60,
  xh_deg: 3.1,
  duel_win_pct: 45,
  kd: 1.1,
  death_tag_pct: { seen_from_edge: 25, crossfire: 10 },
});
const donk = { ttd_ms: 406.25, acc_pct: 82.6, xh_deg: 2.6, duel_win_pct: 57.2, kd: 1.68, death_tag_pct: { seen_from_edge: 24.5, crossfire: 22.1 } };
const progress = { player: "jkowi", matches: [row(1, 500), row(2, 470)], donk } as Schemas["Progress"];
const deathRates: Schemas["GroupDeathRates"][] = [
  { group: "donk pro", deaths: 566, priority_mean: 2, pct: { seen_from_edge: 28, not_traded: 72 } },
  { group: "jkowi", deaths: 155, priority_mean: 2, pct: { seen_from_edge: 29, not_traded: 67 } },
  { group: "donk FACEIT", deaths: 163, priority_mean: 1.8, pct: { seen_from_edge: 25, not_traded: 64 } },
];

/** Render an OBS route with data already in the query cache (no network in tests). */
function render(url: string, seed: (qc: QueryClient) => void, path: string, element: ReactNode): string {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  seed(qc);
  return renderToString(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[url]}>
        <Routes>
          <Route path={path} element={element} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("/obs/progress", () => {
  it("picks the extra charts from ?tag= and the Elo history", () => {
    const elo = eloPoints([{ at: "2026-12-14T10:00:00Z", elo: 1100, level: 5 } as Schemas["EloPoint"]]);
    expect(progressContent(progress.matches, donk, null, [])).toEqual({ tag: undefined, elo: null, secondary: 0 });
    expect(progressContent(progress.matches, donk, "crossfire", []).tag).toBe("crossfire");
    expect(progressContent(progress.matches, donk, "nonsense", []).tag).toBe("seen_from_edge"); // first tag, as the page
    expect(progressContent(progress.matches, donk, "crossfire", elo).secondary).toBe(2);
  });

  it("titles the chosen metric with jkowi's line and donk's dashed reference as text", () => {
    const html = render(
      "/obs/progress?metric=ttd&lang=en",
      (qc) => {
        qc.setQueryData(keys.progress(undefined), progress);
        qc.setQueryData(keys.faceit(), { configured: false, elo: [], missing_demos: [] });
      },
      "/obs/progress",
      <ObsProgress />,
    );
    expect(html).toContain("Progress: Time-to-damage (ms)");
    expect(html).toContain("jkowi, one point per match");
    expect(html).toContain("dashed line = donk on FACEIT (406 ms)");
    expect(html).not.toContain("FACEIT Elo"); // no Elo: left out quietly
    expect(html).not.toContain("Causes of death");
  });

  it("adds the death-cause and Elo panels when asked for and available", () => {
    const html = render(
      "/obs/progress?metric=accuracy&tag=crossfire",
      (qc) => {
        qc.setQueryData(keys.progress(undefined), progress);
        qc.setQueryData(keys.faceit(), { configured: true, elo: [{ at: "2026-12-14T10:00:00Z", elo: 1100, level: 5 }], missing_demos: [] });
      },
      "/obs/progress",
      <ObsProgress />,
    );
    expect(html).toContain("Progress: First shot accurate (%)");
    expect(html).toContain("Causes of death: Caught in a crossfire");
    expect(html).toContain("FACEIT Elo");
    expect(html).toContain("Elo 1,100 · level 5"); // one snapshot: the number, no chart
  });
});

describe("/obs/vs-donk", () => {
  it("labels every group in the death table, in group order, with its deaths", () => {
    const html = renderToString(<DeathTable rows={deathRates} filtered={false} />);
    const order = ["jkowi (me)", "donk (FACEIT)", "donk (tournament)"].map((g) => html.indexOf(g));
    expect(order.every((i) => i >= 0)).toBe(true);
    expect(order).toEqual([...order].sort((a, b) => a - b));
    expect(html).toContain("155 deaths");
    expect(html).toContain("Enemy from the side / unseen");
    expect(html).toContain("29%");
  });

  it("shows the filters from the page URL and the duel counts", () => {
    const html = render(
      "/obs/vs-donk?map=nuke&weapon=rifle&lang=en",
      (qc) =>
        qc.setQueryData(keys.benchmark({ map: "nuke", weapon: "rifle" }), {
          maps: ["nuke"],
          mechanics: [
            { group: "jkowi", engaged: 324, xh_med_deg: 3.2, ttd_med_ms: 500, pct_acc_speed: 60, pct_duel_win: 41 },
            { group: "donk FACEIT", engaged: 446, xh_med_deg: 2.6, ttd_med_ms: 406, pct_acc_speed: 83, pct_duel_win: 57 },
          ] as never,
          death_rates: deathRates,
        }),
      "/obs/vs-donk",
      <ObsVsDonk />,
    );
    expect(html).toContain("Me vs donk");
    expect(html).toContain("Map: Nuke · Weapon: rifle · Enemy appeared: all");
    expect(html).toContain("Duels: jkowi (me) 324 · donk (FACEIT) 446");
    expect(html).toContain("Crosshair error (°)");
    expect(html).toContain("% of deaths by enemies · map filter only");
  });
});
