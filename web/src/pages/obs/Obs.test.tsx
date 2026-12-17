import i18n from "i18next";
import { renderToString } from "react-dom/server";
import { initReactI18next } from "react-i18next";
import { beforeAll, describe, expect, it } from "vitest";
import type { Schemas } from "../../api/client";
import { resources } from "../../i18n/resources";
import { EVIL, makeReplay } from "../../replay/fixture";
import { MatchCard } from "./ObsMatchCard";
import { EvalBar } from "../../review/EvalBar";
import { makeReview } from "../../review/fixture";
import { replayRadarBox, REPLAY_RADAR_BOX } from "../../obs/layout";
import { ObsCoachCard, ReplayOverlay } from "./ObsReplay";

beforeAll(async () => {
  await i18n.use(initReactI18next).init({ resources, lng: "en", interpolation: { escapeValue: false } });
});

const ghost = {
  seen: 1500,
  source: "pro",
  demo_id: EVIL,
  round: 7,
  outcome: "win",
  distance: 1.234,
  frames: [],
  step: 4,
  donk: { team: "T", pos: [] },
  enemy: { team: "CT", pos: [] },
  kills: [],
  shots: [],
};

describe("OBS replay overlay", () => {
  it("keeps a hostile player name as text", () => {
    const html = renderToString(<ReplayOverlay replay={makeReplay({ target_name: EVIL })} clockText="0:01" ended={false} />);
    expect(html).not.toContain("<img");
    expect(html).toContain("&lt;img src=x onerror=&quot;alert(1)&quot;&gt;");
    expect(html).toContain("Mirage");
    expect(html).toContain("Round 3");
    expect(html).toContain("0:01");
    expect(html).not.toContain("ghost donk");
  });

  it("shows the ghost line, legend and the rough-comparison note", () => {
    const html = renderToString(
      <ReplayOverlay replay={makeReplay({ ghost: ghost as never })} clockText="1:05" ended ghostLoose />,
    );
    expect(html).not.toContain("<img");
    expect(html).toContain("Ghost: donk (tournament) · &lt;img");
    expect(html).toContain("round over");
    expect(html).toContain("ghost donk");
    expect(html).toContain("donk&#x27;s enemy");
    expect(html).toContain("rough comparison");
  });

  it("follows the language", async () => {
    await i18n.changeLanguage("id");
    const html = renderToString(<ReplayOverlay replay={makeReplay()} clockText="0:01" ended />);
    await i18n.changeLanguage("en");
    expect(html).toContain("Ronde 3");
    expect(html).toContain("ronde selesai");
  });
});

const mech = (row: string, v: number) => ({
  row,
  engaged: 30,
  xh_med_deg: v / 100,
  ttd_med_ms: v * 5,
  tts_med_ms: v * 4,
  pct_acc_speed: v,
  pct_edge: 3,
  pct_duel_win: v,
});

function detail(over: Partial<Schemas["MatchRow"]> = {}): Schemas["MatchDetail"] {
  return {
    match: {
      demo_id: "abc",
      player: "jkowi",
      source: "faceit",
      map: "de_nuke",
      match_no: 10,
      played_at: "2026-12-15T12:00:00+00:00",
      date_source: "estimate",
      date_known: false,
      started_at: null,
      faceit_match_id: null,
      faceit_url: null,
      rounds: 21,
      rounds_won: 13,
      rounds_lost: 8,
      result: "win",
      kills: 18,
      deaths: 14,
      engaged: 30,
      xh_deg: 4.7,
      ttd_ms: 516,
      acc_pct: 53,
      duel_win_pct: 57,
      top_tag: null,
      top_tag_n: null,
      ...over,
    },
    playdemo: "x",
    tick_rate: 64,
    mechanics: [mech("this_match", 60), mech("other_matches", 50), mech("donk_faceit", 80)] as never,
    death_tags: [
      { tag: "seen_from_edge", n_this: 3, deaths_this: 13, pct_this: 23, pct_other_matches: 30, pct_donk_faceit: 25 },
      { tag: "not_traded", n_this: 10, deaths_this: 13, pct_this: 77, pct_other_matches: 66, pct_donk_faceit: 64 },
    ],
    deaths: [],
    death_summary: { wp_lost_total: null, deaths_with_wp: 0, costliest: [], labels: {}, deaths_avoidable: 0, wp_lost_avoidable: null },
    references_error: null,
    references_state: "fresh",
    rounds: [],
  };
}

describe("OBS match card", () => {
  it("shows result, score, K/D, mechanics with a text verdict, and death causes", () => {
    const html = renderToString(<MatchCard detail={detail()} />);
    expect(html).toContain("Nuke");
    expect(html).toContain("Win");
    expect(html).toContain("13–8");
    expect(html).toContain("1.29"); // 18/14
    expect(html).toContain("(estimated date)");
    expect(html).toContain("▲ better"); // duels won 60 vs 50
    expect(html).toContain("▼ worse"); // time-to-damage 300 vs 250 ms, lower is better
    expect(html).toContain("Enemy from the side / unseen");
    expect(html).toContain("3 of 13 deaths");
    expect(html).not.toContain("Not traded");
  });

  it("keeps text from the API as text", () => {
    const html = renderToString(<MatchCard detail={detail({ player: EVIL as never, map: EVIL })} />);
    expect(html).not.toContain("<img");
    expect(html).toContain("&lt;img");
  });
});

describe("OBS match card: donk on this map", () => {
  it("adds the column when donk has FACEIT duels on the map, and leaves it out otherwise", () => {
    const d = detail();
    const withMap = renderToString(<MatchCard detail={{ ...d, mechanics: [...d.mechanics, mech("donk_faceit_map", 70)] as never }} />);
    expect(withMap).toContain("donk on Nuke");
    expect(renderToString(<MatchCard detail={d} />)).not.toContain("donk on");
  });
});

describe("OBS replay with Game Review (?eval=1, ?moments=1, ?coach=1)", () => {
  const R = makeReview();

  it("takes room for the review strip from the radar only for the parts shown", () => {
    expect(replayRadarBox(false, false)).toEqual(REPLAY_RADAR_BOX);
    const both = replayRadarBox(true, true);
    expect(both.width).toBe(REPLAY_RADAR_BOX.width);
    expect(both.height).toBeLessThan(replayRadarBox(true, false).height);
    expect(replayRadarBox(true, false).height).toBeLessThan(replayRadarBox(false, true).height);
  });

  it("draws only the asked-for part of the eval bar, with nothing clickable", () => {
    const marksOnly = renderToString(
      <EvalBar steps={R.steps} moments={R.moments} t0={1000} t1={2000} tick={1500} tickRate={64} chart={false} />,
    );
    expect(marksOnly).not.toContain("<svg");
    expect(marksOnly).toContain("??");
    expect(marksOnly).not.toContain("<button");
    const chartOnly = renderToString(<EvalBar steps={R.steps} moments={R.moments} t0={1000} t1={2000} tick={1500} tickRate={64} marks={false} />);
    expect(chartOnly).toContain("<svg");
    expect(chartOnly).not.toContain("??");
  });

  it("shows the coaching card of a stop: label, sentences, hindsight apart, how to continue", () => {
    const html = renderToString(<ObsCoachCard moment={{ ...R.moments[2], opponent: EVIL }} />);
    expect(html).toContain("Blunder");
    expect(html).toContain("You died: win chance 40% → 10%.");
    expect(html).toContain("Hindsight");
    expect(html).toContain("Space: continue");
    expect(html).not.toContain("<img");
  });
});
