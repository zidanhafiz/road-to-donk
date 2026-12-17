import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import i18n from "i18next";
import { renderToString } from "react-dom/server";
import { initReactI18next } from "react-i18next";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeAll, describe, expect, it } from "vitest";
import type { Schemas } from "../api/client";
import { keys } from "../api/queries";
import { resources } from "../i18n/resources";
import { MatchReview } from "../pages/MatchReview";
import { makeCase } from "../review/refFixture";
import { toneClass } from "../ui/helpers";

const EVIL = "<img src=x onerror=alert(1)>";
const ESCAPED = "&lt;img src=x onerror=alert(1)&gt;";
const DEMO = "abc123";

const facts: Schemas["DeathFacts"] = {
  saw_first_s: 0.55, seen_first_s: null, killer_never_seen: null, killer_watched_s: null, killer_at_edge: null,
  last_shot_speed: null, last_shot_weapon: null, crossfire_viewers: 2, flashed_by: null, teammates_alive: 1,
  after_round_end: null,
};

const row: Schemas["MatchRow"] = {
  demo_id: DEMO, player: "jkowi", source: "faceit", map: "nuke", match_no: 10, played_at: "2026-12-15T12:00:00+00:00", date_source: "faceit", date_known: true,
  started_at: null, faceit_match_id: "1-x", faceit_url: "https://www.faceit.com/en/cs2/room/1-x", rounds: 2,
  rounds_won: 13, rounds_lost: 8, result: "win", kills: 18, deaths: 14, engaged: 30, xh_deg: 4.7, ttd_ms: 516,
  acc_pct: 53, duel_win_pct: 57.5, top_tag: "crossfire", top_tag_n: 3,
};

const detail: Schemas["MatchDetail"] = {
  match: row,
  playdemo: "1-x-1-1",
  tick_rate: 64,
  mechanics: [
    { row: "this_match", engaged: 30, xh_med_deg: 4.7, ttd_med_ms: 516, tts_med_ms: 391, pct_acc_speed: 53, pct_edge: 3, pct_duel_win: 57 },
    { row: "donk_faceit_map", engaged: 80, xh_med_deg: 2.25, ttd_med_ms: 400, tts_med_ms: 300, pct_acc_speed: 70, pct_edge: 4, pct_duel_win: 60 },
  ],
  death_tags: [{ tag: "crossfire", n_this: 3, deaths_this: 14, pct_this: 21, pct_other_matches: 15, pct_donk_faceit: 10 }],
  // API order: costliest first. The coach knows the round-12 death as #1 (its priority rank); the page calls it #2.
  deaths: [
    { rank: 2, cost_rank: 1, round: 5, time: "0:45", side: "T", killer: "Enemy", killer_weapon: "ak47", headshot: false,
      kill_type: "enemy", tags: [], priority: 0, facts, goto_tick: 30000, death_tick: 30320,
      wp_before: 0.62, wp_after: 0.18, wp_lost: 0.44, wp_n: 143, label: "blunder", moment_idx: 3,
      reference: {
        status: "suggest", level: "L1", n: 30, n_donk: 3, own_choice: "solo_peek", best: "hold", against: "others",
        diff: 0.2104, decision_tick: 29900, map: "nuke",
        examples: [
          { demo_id: "pro1", round: 2, tick: 12767, steamid: "765", is_donk: false, source: "pro", map: "nuke", distance: 1.3,
            wp_delta: 0.2059, choice: "hold", replay_player: "donk" },
          { demo_id: "f2", round: 4, tick: 9000, steamid: "766", is_donk: true, source: "faceit", map: "nuke", distance: 1.7,
            wp_delta: 0.3, choice: "hold", replay_player: "donk" },
          { demo_id: "pro3", round: 9, tick: 5000, steamid: "767", is_donk: false, source: "pro", map: "mirage", distance: 2.1,
            wp_delta: 0.4, choice: "hold", replay_player: "donk" },
        ],
        text: [{ key: "ref.short.suggest_others", params: { best: "hold", diff_pp: 21, n: 30, level: "L1" }, hindsight: false }],
      } },
    { rank: 1, cost_rank: 2, round: 12, time: "1:40", side: "T", killer: EVIL, killer_weapon: "awp", headshot: true, kill_type: "enemy",
      tags: ["lost_first_sight", "crossfire"], priority: 5, facts, goto_tick: 83909, death_tick: 84229,
      wp_before: 0.41, wp_after: 0.12, wp_lost: 0.29, wp_n: null, label: "mistake", moment_idx: 1, reference: null },
  ],
  death_summary: {
    wp_lost_total: 0.73,
    deaths_with_wp: 2,
    costliest: [
      { cost_rank: 1, round: 5, time: "0:45", wp_before: 0.62, wp_after: 0.18, wp_lost: 0.44 },
      { cost_rank: 2, round: 12, time: "1:40", wp_before: 0.41, wp_after: 0.12, wp_lost: 0.29 },
    ],
    labels: { blunder: 1, mistake: 1 },
    deaths_avoidable: 2,
    wp_lost_avoidable: 0.73,
  },
  references_error: null,
  references_state: "fresh",
  rounds: [
    { round_num: 1, side: "T", result: "win", kills: 2, died: false, tags: [], death_tick: null, goto_tick: null,
      duels: 3, duels_won: 2, freeze_end_tick: 4767, end_tick: 9096 },
    { round_num: 12, side: "T", result: "loss", kills: 0, died: true, tags: ["crossfire"], death_tick: 84229,
      goto_tick: 83909, duels: 1, duels_won: 0, freeze_end_tick: 77000, end_tick: 90000 },
  ],
};

// The AI review (Phase 9: one short review instead of the AI coach and the match summary), mode on.
const aiResult: Schemas["AiSummaryResult"] = {
  result: {
    verdict: `You won. ${EVIL}`,
    points: [
      { kind: "fix", title: `Crossfires ${EVIL}`, detail: "3/14 deaths.", rounds: [12] },
      { kind: "keep", title: "Opening kills", detail: "Good entries.", rounds: [] },
      { kind: "fix", title: "Slow shots", detail: "516 ms.", rounds: [5] },
    ],
    drills: [{ name: "Deathmatch", how: "10 min", for_point: 1 }],
    rewatch: [{ round: 12, tick: 83909, look_for: `Watch ${EVIL}` }],
    hindsight: [],
  },
  passed: false,
  problems: [`number 99 not in input ${EVIL}`],
  model: "claude-sonnet-5-5",
  fallback_models: ["claude-opus-5-5"],
  attempts: 2,
  input_tokens: 6701,
  output_tokens: 2618,
  created_at: "2026-12-15T07:49:11+00:00",
  stale: true,
  lang: "en",
  via: "direct",
};
const ai: Schemas["AiSummaryState"] = {
  mode: "match_summary", allowed: true, available: false, model: "claude-sonnet-5-5",
  estimate: { input_tokens: 6088, output_tokens: 2000, usd: 0.0315, method: "chars" }, result: aiResult,
};
const aiSettings: Schemas["AiSettingsState"] = {
  mode: "match_summary", model: "claude-sonnet-5-5", modes: ["off", "match_summary", "round_on_demand"],
  models: ["claude-sonnet-5-5", "claude-haiku-5-5"], available: true,
};

/** A stats row with every column: zeros and nulls, then the overrides. */
function statsRow(row: Schemas["StatsRow"]["row"], o: Partial<Schemas["StatsRow"]> = {}): Schemas["StatsRow"] {
  const nulls = Object.fromEntries(
    ["kpr", "dpr", "kd", "adr", "kast_pct", "hs_kill_pct", "multikill_pct", "open_win_pct", "open_att_pct", "survived_pct",
      "xh_med_deg", "ttd_med_ms", "tts_med_ms", "pct_acc_speed", "pct_edge", "pct_duel_win", "acc_pct", "first_acc_pct",
      "spray_acc_pct", "head_acc_pct", "flashes_pr", "enemies_per_flash", "blind_s_per_flash", "team_per_flash",
      "flash_assists_pr", "util_dmg_pr", "smokes_pr", "he_pr", "fire_pr", "util_at_death", "trade_kills_pr", "trade_ms",
      "traded_death_pct", "trade_chances", "trade_chances_won", "trade_chance_pct", "clutch_pct", "clutch_kills_per"].map((k) => [k, null]),
  );
  const zeros = Object.fromEntries(
    ["flashes", "matches", "rounds", "kills", "deaths", "assists", "open_att", "open_won", "engaged", "clutch_att", "clutch_won", "clutch_saved",
      "clutch_1_att", "clutch_1_won", "clutch_2_att", "clutch_2_won", "clutch_3p_att", "clutch_3p_won"].map((k) => [k, 0]),
  );
  return { ...nulls, ...zeros, row, ...o } as Schemas["StatsRow"];
}

const stats: Schemas["MatchStats"] = {
  map: "nuke",
  compare_row: "donk_faceit",
  min_n: 5,
  rows: [
    statsRow("this_match", { matches: 1, rounds: 22, kills: 16, deaths: 17, assists: 6, adr: 99, open_won: 6, open_att: 7,
      xh_med_deg: 6.04, acc_pct: 28.6, clutch_att: 3, clutch_3p_att: 3, clutch_kills_per: 1, trade_chances: 2, trade_chances_won: 0, flashes: 1, flashes_pr: 0.05, enemies_per_flash: 0 }),
    statsRow("other_matches", { matches: 16, rounds: 320, adr: 88.9, xh_med_deg: 3.5, trade_chances: 83, trade_chances_won: 33 }),
    statsRow("donk_faceit_map", { matches: 1, rounds: 29, adr: 100.7 }),
    statsRow("donk_faceit", { matches: 12, rounds: 248, adr: 134.4, open_won: 63, open_att: 88, xh_med_deg: 2.6, acc_pct: 19.2,
      clutch_att: 20, clutch_won: 4, clutch_3p_att: 13, clutch_kills_per: 0.85, trade_chances: 37, trade_chances_won: 20, flashes: 139, flashes_pr: 0.56, enemies_per_flash: 0.62 }),
    statsRow("donk_pro", { matches: 39, rounds: 838, adr: 110.5 }),
  ],
};

const labels: Schemas["DeathTagLabel"][] = [
  { round_num: 12, death_tick: 84229, tag: "crossfire", verdict: "wrong", note: `one enemy ${EVIL}`, labeled_at: "2026-12-15T08:00:00+00:00" },
];

function render(
  lang: "en" | "id",
  state: Schemas["AiSummaryState"] = ai,
  url = `/match/${DEMO}`,
  tagLabels: Schemas["DeathTagLabel"][] | null = labels, // null: not loaded yet
): string {
  void i18n.changeLanguage(lang);
  const qc = new QueryClient();
  qc.setQueryData(keys.matches("jkowi"), { player: "jkowi", matches: [row], recent: null });
  qc.setQueryData(keys.match(DEMO, "jkowi"), detail);
  qc.setQueryData(keys.aiSettings(), aiSettings);
  qc.setQueryData(keys.aiSummary(DEMO, lang, "jkowi"), { ...state, result: state.result && { ...state.result, lang } });
  qc.setQueryData(keys.stats(DEMO, "jkowi"), stats);
  if (tagLabels) qc.setQueryData(keys.labels(DEMO, "jkowi"), tagLabels);
  return renderToString(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[url]}>
        <Routes>
          <Route path="match/:demoId?" element={<MatchReview />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const TABS = ["overview", "ai", "mechanics", "deaths"] as const;

/** Every tab of the page, one after the other (only the open tab is rendered). `query` without ?tab=. */
function renderAll(lang: "en" | "id", state: Schemas["AiSummaryState"] = ai, query = "", tagLabels: Schemas["DeathTagLabel"][] | null = labels): string {
  return TABS.map((tab) => render(lang, state, `/match/${DEMO}?${query ? `${query}&` : ""}tab=${tab}`, tagLabels)).join("\n");
}

beforeAll(async () => {
  await i18n.use(initReactI18next).init({ resources, lng: "en", interpolation: { escapeValue: false } });
});

describe("MatchReview markup", () => {
  it("keeps hostile names and model text as text", () => {
    const html = renderAll("en");
    expect(html).not.toContain("<img");
    expect(html).toContain(`${ESCAPED} (awp, HS)`); // killer
    expect(html).toContain(`You won. ${ESCAPED}`); // verdict
    expect(html).toContain(`Crossfires ${ESCAPED}`); // a point
    expect(html).toContain(`Watch ${ESCAPED}`); // a death to rewatch
    expect(html).toContain(`number 99 not in input ${ESCAPED}`); // check problems
  });

  it("shows KPIs, the FACEIT link, the tables and the deaths in English", () => {
    const html = renderAll("en");
    expect(html).toContain("13-8");
    expect(html).toContain("58%"); // halfEven: 57.5 -> 58
    expect(html).toContain("516 ms");
    expect(html).toContain('href="https://www.faceit.com/en/cs2/room/1-x"');
    expect(html).toContain("donk FACEIT on nuke");
    expect(html).toContain("donk FACEIT on nuke: 2.2°"); // KPI tile: crosshair 2.25 with 1 decimal, halfEven like Python
    expect(html).toContain("3/14");
    expect(html).toContain("#2 · Round 12 · 1:40");
    expect(html).toContain("Saw first, lost the duel, Caught in a crossfire");
    expect(html).toContain("you saw them 0.55 s first; 2 enemies saw you; not traded (1 teammates alive)");
    expect(html).toContain("demo_gototick 83909");
    expect(html).toContain("playdemo 1-x-1-1");
  });

  it("orders deaths by win probability lost and sums up what they cost", () => {
    const html = renderAll("en");
    const first = html.indexOf('id="death-1"');
    const second = html.indexOf('id="death-2"');
    expect(first).toBeGreaterThan(-1);
    expect(second).toBeGreaterThan(first);
    expect(html.slice(first, second)).toContain("#1 · Round 5 · 0:45");
    expect(html.slice(second)).toContain("#2 · Round 12 · 1:40");
    expect(html).toContain("≈ 0.7 rounds");
    expect(html).toContain("over 2 deaths");
    expect(html).toContain(`href="/match/${DEMO}?tab=deaths#death-1"`); // costliest tile -> its card on the Deaths tab
    expect(html).toContain("−40%"); // 60% -> 20%, rounded to 5%
    expect(html).toContain("60% → 20%");
    expect(html).toContain("60% before this death, 20% after (from 143 similar game states");
    expect(html).toContain("40% before this death, 10% after: you were the last one alive");
  });

  it("links rounds and deaths to the radar replay at the right tick", () => {
    const html = renderAll("en");
    expect(html).toContain(`href="/replay/${DEMO}/1?t=4767"`); // round start (freeze end)
    expect(html).toContain(`href="/replay/${DEMO}/12?t=83909"`); // the death card and the AI review's rewatch link
    // colour is never alone: each round names its result in text
    expect(html).toMatch(/Round 1 · T · Win · kills 2 · duels won 2\/3/);
    expect(html).toMatch(/Round 12 · T · Loss · kills 0 · duels won 0\/1 · death: Caught in a crossfire/);
  });

  it("keeps the player and ?lang= in the replay links", () => {
    const html = render("en", ai, `/match/${DEMO}?lang=id`);
    expect(html).toContain(`href="/replay/${DEMO}/1?t=4767&amp;lang=id"`); // Overview: the round strip
  });

  it("AI review tab: the merged review with its warnings and meta; no AI coach section any more", () => {
    const html = render("en", ai, `/match/${DEMO}?tab=ai`);
    expect(html).toContain("AI review");
    expect(html).toContain("older Game Review data or an older prompt"); // stale
    expect(html).toContain("failed the number check");
    expect(html).toContain("claude-sonnet-5-5 (fallback to claude-opus-5-5) · direct call · attempts: 2 · tokens in/out: 6,701/2,618");
    expect(html).toContain(`href="/replay/${DEMO}/12?t=83909"`); // rewatch link
    expect(html).not.toContain("AI coach review");
    expect(html).not.toContain("<summary>Regenerate</summary>"); // no key: no regenerate control
  });

  it("offers a paid regenerate only behind a confirmation checkbox", () => {
    const html = render("en", { ...ai, available: true }, `/match/${DEMO}?tab=ai`);
    expect(html).toContain("Yes, regenerate (paid, ~$0.032); the current answer will be replaced");
    expect(html).toMatch(/<button[^>]*disabled=""[^>]*>Regenerate<\/button>/);
  });

  it("without a review: explains the key, or offers one with the cost", () => {
    const none = { ...ai, result: null };
    const tab = `/match/${DEMO}?tab=ai`;
    expect(render("en", none, tab)).toContain("Set LLM_API_KEY");
    const html = render("en", { ...none, available: true }, tab);
    expect(html).toContain("Generate review (~$0.032)");
    expect(html).not.toContain("Yes, generate (paid)"); // the confirmation step needs a click first
  });

  it("shows each tag's label as pressed ✓ / ✗ buttons with the note, and counts the labelled tags", () => {
    const html = renderAll("en");
    expect(html).toMatch(/aria-pressed="false" aria-label="Saw first, lost the duel: correct"/);
    expect(html).toMatch(/aria-pressed="false" aria-label="Saw first, lost the duel: wrong"/);
    expect(html).toMatch(/aria-pressed="true" aria-label="Caught in a crossfire: wrong"/);
    expect(html).toContain(`title="one enemy ${ESCAPED}"`); // the note, as text
    expect(html).not.toContain("disabled=\"\" aria-label=\"Saw first"); // loaded: buttons usable
    expect(html).toContain("1/2 tags labelled.");
    expect(renderAll("id")).toContain("1/2 tag sudah dilabeli.");
  });

  it("waits for the labels before the ✓ / ✗ buttons can be used", () => {
    const html = render("en", ai, `/match/${DEMO}?tab=deaths`, null);
    expect(html).toMatch(/aria-pressed="false"[^>]*disabled=""/);
    expect(html).toContain("0/2 tags labelled.");
  });

  it("G9b: shows each death's label, its pro reference, the decision-point replay and the ghost examples", () => {
    const html = renderAll("en");
    const first = html.slice(html.indexOf('id="death-1"'), html.indexOf('id="death-2"'));
    expect(first).toContain("Blunder");
    expect(first).toContain("What usually worked here: hold, +21 pp compared with the other choices (30 similar cases, same map and side, nearby position).");
    // decision point 29900 - 3 s at 64 tick = 29708
    expect(first).toContain(`href="/replay/${DEMO}/5?t=29708"`);
    expect(first).toContain("Decision point");
    // examples as replay links with the ghost, donk first; the other-map example has no ghost
    const donk = first.indexOf(`href="/replay/${DEMO}/5?t=29708&amp;ref=30320&amp;ex=2"`);
    const pro = first.indexOf(`href="/replay/${DEMO}/5?t=29708&amp;ref=30320&amp;ex=1"`);
    expect(donk).toBeGreaterThan(-1);
    expect(pro).toBeGreaterThan(donk);
    expect(first).toContain("donk: hold +30");
    expect(first).toContain("a pro: hold +21");
    expect(first).toContain("a pro: hold +40 · other map (mirage), no ghost");
    expect(first).not.toContain("ex=3");
    const second = html.slice(html.indexOf('id="death-2"'));
    expect(second).toContain("Mistake");
    expect(second.split("Coach")[0]).not.toContain("Pro reference");
  });

  it("G9b: the summary adds the win probability lost through avoidable deaths and the label counts", () => {
    const html = renderAll("en");
    expect(html).toContain("Lost through avoidable deaths");
    expect(html).toContain("2 deaths labelled mistake or blunder");
    expect(html).toContain("Blunder 1 · Mistake 1");
    const id = renderAll("id");
    expect(id).toContain("Hilang dari kematian bisa-dihindari");
    expect(id).toContain("Yang biasanya berhasil di sini: tahan posisi, +21 poin dibanding pilihan lain");
    expect(id).toContain("map lain (mirage), tanpa ghost");
  });

  it("G9b: says when references could not be built", () => {
    const qc = { ...detail, references_error: `ValueError: no reference demos ${EVIL}` };
    void i18n.changeLanguage("en");
    const c = new QueryClient();
    c.setQueryData(keys.matches("jkowi"), { player: "jkowi", matches: [row], recent: null });
    c.setQueryData(keys.match(DEMO, "jkowi"), qc);
    const html = renderToString(
      <QueryClientProvider client={c}>
        <MemoryRouter initialEntries={[`/match/${DEMO}?tab=deaths`]}>
          <Routes>
            <Route path="match/:demoId?" element={<MatchReview />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(html).toContain(`Pro references could not be built for this match: ValueError: no reference demos ${ESCAPED}`);
  });

  it("references not built yet: the deaths show a loading line, then the references from /api/references", () => {
    // the match detail came without references (stale cache): an enemy death without one waits for them
    const stale: Schemas["MatchDetail"] = { ...detail, references_state: "stale", deaths: detail.deaths.map((d) => ({ ...d, reference: null })) };
    const page = (refs?: Schemas["MatchReferences"]) => {
      void i18n.changeLanguage("en");
      const c = new QueryClient();
      c.setQueryData(keys.matches("jkowi"), { player: "jkowi", matches: [row], recent: null });
      c.setQueryData(keys.match(DEMO, "jkowi"), stale);
        if (refs) c.setQueryData(keys.references(DEMO, "jkowi"), refs);
      return renderToString(
        <QueryClientProvider client={c}>
          <MemoryRouter initialEntries={[`/match/${DEMO}?tab=deaths`]}>
            <Routes>
              <Route path="match/:demoId?" element={<MatchReview />} />
            </Routes>
          </MemoryRouter>
        </QueryClientProvider>,
      );
    };
    const loading = page();
    expect(loading.split("Looking for similar situations of donk and pros…").length - 1).toBe(2); // both enemy deaths
    expect(loading).not.toContain("What usually worked here");
    // the round-5 death has a case: its short result fills the card; the round-12 death has none
    const refs: Schemas["MatchReferences"] = {
      demo_id: DEMO, player: "jkowi", map: "nuke", references_version: 3, n_ref_demos: 51, seconds: 1.2,
      cases: [makeCase({ round: 5, death_tick: 30320 })],
    };
    const html = page(refs);
    expect(html).not.toContain("Looking for similar situations");
    const first = html.slice(html.indexOf('id="death-1"'), html.indexOf('id="death-2"'));
    expect(first).toContain("What usually worked here: hold, +21 pp compared with the other choices");
    expect(first).toContain("Decision point");
    expect(html.slice(html.indexOf('id="death-2"')).split("Coach")[0]).not.toContain("Pro reference");
  });

  it("opens on the Overview and renders only the open tab, named in ?tab=", () => {
    const overview = render("en");
    expect(overview).toMatch(/role="tablist" aria-label="Parts of this review"/);
    expect(overview).toMatch(/aria-selected="true"[^>]*>.*Overview<\/button>/);
    expect(overview).toContain("516 ms"); // KPI tiles
    expect(overview).toContain("What your deaths cost");
    expect(overview).not.toContain("demo_gototick"); // the death cards are on the Deaths tab
    expect(overview).not.toContain("Causes of death");
    const deaths = render("en", ai, `/match/${DEMO}?tab=deaths`);
    expect(deaths).toMatch(/aria-selected="true"[^>]*>.*Deaths<\/button>/);
    expect(deaths).toContain("Causes of death");
    expect(deaths).toContain("demo_gototick 83909");
    expect(deaths).not.toContain("516 ms");
    expect(render("en", ai, `/match/${DEMO}?tab=nonsense`)).toContain("What your deaths cost"); // unknown: Overview
    expect(render("en", ai, `/match/${DEMO}?tab=mechanics`)).toContain("donk FACEIT on nuke");
    expect(render("id", ai, `/match/${DEMO}?tab=ai`)).toMatch(/aria-selected="true"[^>]*>.*Review AI<\/button>/);
  });

  it("Mechanics: General by default, one row per comparison group, this match coloured against donk", () => {
    const html = render("en", ai, `/match/${DEMO}?tab=mechanics`);
    expect(html).toMatch(/role="tablist" aria-label="Mechanics views"/);
    expect(html).toMatch(/aria-selected="true"[^>]*>.*General<\/button>/);
    for (const name of ["This match", "You, all other matches", "donk FACEIT on nuke", "donk FACEIT", "donk pro"]) expect(html).toContain(name);
    expect(html).toContain("16 matches · 320 rounds");
    expect(html).toContain("16 / 17 / 6"); // K / D / A
    expect(html).toContain('title="Damage to enemies per round, capped at the health they had left."'); // column definition
    expect(html).toContain("This match is coloured against donk FACEIT");
    // ADR 99 vs donk 134.4: worse; opening duels 6/7 (86%) vs 63/88 (72%): better, and 7 attempts >= 5, so coloured
    expect(html).toMatch(new RegExp(`${toneClass("worse")}[^"]*">99<`));
    expect(html).toMatch(new RegExp(`${toneClass("better")}[^"]*">6/7 · 86%<`));
    // other rows are never coloured
    expect(html).not.toMatch(new RegExp(`${toneClass("worse")}[^"]*">134<`));
  });

  it("Mechanics: aim, utility, trades and clutches views; small samples stay uncoloured", () => {
    const aim = render("en", ai, `/match/${DEMO}?tab=mechanics&view=aim`);
    expect(aim).toMatch(new RegExp(`${toneClass("worse")}[^"]*">6.0°<`)); // crosshair: lower is better
    expect(aim).toMatch(new RegExp(`${toneClass("better")}[^"]*">29%<`)); // accuracy 28.6 vs 19.2
    const utility = render("en", ai, `/match/${DEMO}?tab=mechanics&view=utility`);
    expect(utility).toMatch(new RegExp(`${toneClass("worse")}[^"]*">0.05<`));
    expect(utility).toContain("dropped grenade counts as thrown");
    expect(utility).toMatch(/class="_n_[a-z0-9]+">0.00</); // enemies per flash over 1 flash: not coloured
    const trades = render("en", ai, `/match/${DEMO}?tab=mechanics&view=trades`);
    expect(trades).toMatch(/">0\/2 · 0%</); // 2 chances < 5: not coloured
    expect(trades).not.toMatch(new RegExp(`${toneClass("worse")}[^"]*">0/2`));
    expect(trades).toContain("33/83 · 40%");
    const clutches = render("en", ai, `/match/${DEMO}?tab=mechanics&view=clutches`);
    expect(clutches).toContain("0/3 · 0%"); // 1v3+, too few to colour
    expect(clutches).toContain(">0/0<"); // 1v1 never played
    expect(clutches).toContain("4/20 · 20%");
    expect(clutches).toContain("compare 1v1 and 1v2 first");
    const table = clutches.slice(clutches.indexOf("<table"), clutches.indexOf("</table>"));
    expect(table).not.toContain(toneClass("better")); // kills per clutch too: 3 clutches < 5
    expect(render("en", ai, `/match/${DEMO}?tab=mechanics&view=nonsense`)).toMatch(/aria-selected="true"[^>]*>.*General<\/button>/);
    const id = render("id", ai, `/match/${DEMO}?tab=mechanics&view=trades`);
    expect(id).toMatch(/aria-selected="true"[^>]*>.*Trade<\/button>/);
    expect(id).toContain("Kesempatan trade");
    expect(id).toContain("16 match · 320 ronde");
  });

  it("speaks Indonesian with Indonesian number formats", () => {
    const html = renderAll("id", { ...ai, available: true, result: null });
    expect(html).toContain("Buat review (~$0,032)");
    expect(html).toContain("#2 · Ronde 12 · 1:40");
    expect(html).toContain("≈ 0,7 ronde");
    expect(html).toContain("kamu lihat");
    expect(html).toContain("2,2°");
  });
});
