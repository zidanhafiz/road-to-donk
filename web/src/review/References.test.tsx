import i18n from "i18next";
import type { ReactNode } from "react";
import { renderToString } from "react-dom/server";
import { initReactI18next } from "react-i18next";
import { beforeAll, describe, expect, it } from "vitest";
import { resources } from "../i18n/resources";
import { makeReplay } from "../replay/fixture";
import { ghostInfo, ghostLegend } from "../replay/ghostText";
import { CoachCard } from "./CoachCard";
import { makeReview } from "./fixture";
import { MomentsPanel } from "./MomentsPanel";
import {
  type ReferencesState,
  ReferencesContext,
  caseForMoment,
  chipOf,
  decisionStart,
  ghostable,
  groupCaseItems,
  orderedExamples,
  parseFollow,
  parseRefGhost,
} from "./referenceModel";
import { makeCase } from "./refFixture";
import { FollowNote } from "./RefGhostNote";

beforeAll(async () => {
  await i18n.use(initReactI18next).init({ resources, lng: "en", interpolation: { escapeValue: false } });
});

const R = makeReview();
const death = R.moments[2]; // round 3, tick 1700
const C = makeCase({ round: 3, death_tick: 1700 });
const noop = () => {};
const nav = { onContinue: noop, onPrev: noop, onNext: undefined, onNextRound: noop, onClose: noop };

function withRefs(state: Partial<ReferencesState>, node: ReactNode, lang: "en" | "id" = "en") {
  void i18n.changeLanguage(lang);
  return renderToString(
    <ReferencesContext.Provider value={{ loading: false, map: "mirage", cases: [C], onGhost: noop, ...state }}>{node}</ReferencesContext.Provider>,
  );
}

const card = (state: Partial<ReferencesState> = {}, lang: "en" | "id" = "en") =>
  withRefs(state, <CoachCard moment={death} n={2} total={2} nav={nav} />, lang);

describe("reference model", () => {
  it("finds the case of a death moment only", () => {
    expect(caseForMoment([C], death)).toBe(C);
    expect(caseForMoment([C], R.moments[1])).toBeUndefined(); // a kill
    expect(caseForMoment([C], { type: "death", tick: 1701 })).toBeUndefined();
    expect(caseForMoment(undefined, death)).toBeUndefined();
  });

  it("groups the case's sentences; choice rows become the table", () => {
    const g = groupCaseItems(C.items);
    expect(g.you.map((i) => i.key)).toEqual(["ref.you_did"]);
    expect(g.similar.map((i) => i.key)).toEqual(["ref.similar"]);
    expect(g.suggestion.map((i) => i.key)).toEqual(["ref.suggest.vs_others"]);
    expect(g.avoidance.map((i) => i.key)).toEqual(["ref.avoidance.split"]);
    expect(g.caveat).toHaveLength(1);
    expect(g.hindsight.every((i) => i.hindsight)).toBe(true);
    expect(Object.values(g).flat().some((i) => i.key.startsWith("ref.choice_row."))).toBe(false);
    const known = groupCaseItems([{ key: "ref.radar.all_known", params: { alive: 3 }, hindsight: false }]);
    expect(known.you).toHaveLength(1); // the radar showed it: a known fact, not hindsight
  });

  it("chip, examples order, ghost on the same map only, decision start, URL params", () => {
    expect(chipOf(C.suggestion)).toEqual({ status: "suggest", best: "hold", pp: 21 });
    expect(chipOf({ status: "no_clear", best: "hold", diff: 0.1 })).toEqual({ status: "no_clear" });
    expect(orderedExamples(C.examples).map((x) => x.n)).toEqual([2, 1, 3]); // donk first, numbers kept
    expect(C.examples.map((e) => ghostable(e, "de_mirage"))).toEqual([true, true, false]);
    expect(decisionStart(56099, 64)).toBe(55907);
    expect(parseRefGhost(new URLSearchParams("ref=56313&ex=2"))).toEqual({ death: 56313, ex: 2 });
    expect(parseRefGhost(new URLSearchParams("ref=56313"))).toEqual({ death: 56313, ex: 1 });
    expect(parseRefGhost(new URLSearchParams("ref=x&ex=2"))).toBeUndefined();
    expect(parseFollow(new URLSearchParams("follow=76561190000000002"))).toBe("76561190000000002");
    expect(parseFollow(new URLSearchParams("follow=<b>"))).toBeUndefined();
  });
});

describe("references in the coaching card", () => {
  it("fills the references section: you did, situation, table, suggestion, context, caveat, ghosts, hindsight", () => {
    const html = card();
    const refs = html.slice(html.indexOf('data-slot="references"'));
    expect(refs).toContain("What you did: solo peek. Win chance 25% → 5% over the next 10 s.");
    expect(refs).toContain("Your decision point, 2.5 s before the fight: T at BombsiteA · 5v5 · 0:30 into the round");
    expect(refs).toContain("grenades: none");
    expect(refs).toContain("Similar situations that also led to a fight: 30 (donk: 3)");
    // the table: every choice, few-case rows marked (grey) and never suggested
    expect(refs).toMatch(/<th scope="row">hold<span[^>]*>usually worked<\/span><\/th><td[^>]*>23%<\/td><td[^>]*>7<\/td><td[^>]*>\+20<\/td><td[^>]*>57%<\/td>/);
    expect(refs).toMatch(/<tr class="[^"]*_few_[^"]*_own_[^"]*" title="Too few cases[^"]*"><th scope="row">solo peek<span[^>]*>you<\/span><span[^>]*>few cases<\/span>/);
    expect(refs).toContain("−16"); // rotate, few cases
    expect(refs).not.toContain("(your choice): 10% of cases"); // choice rows are the table, not sentences
    expect(refs).toContain("What usually worked here: hold.");
    expect(refs).toContain("Context, not advice: in 73% of 77 similar spots");
    expect(refs).toContain("Pros have comms and sound that a demo does not show. This is what usually worked, not the one right answer.");
    // ghost buttons, donk first; the other-map example has none
    expect(refs).toContain("Watch what worked (ghost, synced at your decision point)");
    expect(refs.indexOf("donk: hold +30")).toBeLessThan(refs.indexOf("a FACEIT player: hold +21"));
    expect(refs).toContain("a FACEIT player: hold +53 · other map (nuke), no ghost");
    expect(refs.match(/<button type="button" class="[^"]*exampleBtn/g)).toHaveLength(2);
    // hindsight in its own box, after everything else
    const box = refs.indexOf('aria-label="Hindsight"');
    expect(box).toBeGreaterThan(refs.indexOf("Watch what worked"));
    expect(refs.slice(box)).toContain("none of the 5 enemies alive were on your radar");
  });

  it("marks the example being played", () => {
    const html = card({ active: { death: 1700, ex: 2 } });
    expect(html).toMatch(/aria-pressed="true"[^>]*>.*donk: hold \+30.*playing/);
    expect(html.match(/aria-pressed="true"/g)).toHaveLength(1);
    expect(card({ active: { death: 9999, ex: 2 } })).not.toContain('aria-pressed="true"');
  });

  it("no ghost buttons without a handler; loading, error and no-case states", () => {
    expect(card({ onGhost: undefined })).not.toContain("exampleBtn");
    expect(card({ loading: true, cases: undefined })).toContain("Looking for similar situations of donk and pros");
    expect(card({ error: "HTTP 500" })).toContain("References are not available: HTTP 500");
    expect(card({ cases: [] })).toContain("No reference for this death");
    const kill = withRefs({}, <CoachCard moment={R.moments[1]} n={1} total={2} nav={nav} />);
    expect(kill).toContain("References are made for deaths only");
  });

  it("speaks Indonesian", () => {
    const html = card({}, "id");
    expect(html).toContain("Titik keputusanmu, 2,5 dtk sebelum duel");
    expect(html).toContain("Yang biasanya berhasil di sini: tahan posisi.");
    expect(html).toContain("Tonton yang berhasil");
    expect(html).toContain("map lain (nuke), tanpa ghost");
    void i18n.changeLanguage("en");
  });
});

describe("references in the moments panel", () => {
  const panel = (cases = [C]) =>
    withRefs({ cases }, <MomentsPanel moments={R.moments} decisiveIdx={2} activeIdx={null} t0={1000} tickRate={64} onSeek={noop} />);

  it("adds a compact chip to the death's row", () => {
    const html = panel();
    expect(html).toContain("Pro ref: hold +21");
    expect(html.match(/Pro ref/g)).toHaveLength(1); // only the death
    const nc = makeCase({ round: 3, death_tick: 1700, suggestion: { ...C.suggestion, status: "no_clear" } });
    expect(panel([nc])).toContain("Pro ref: no clear better choice");
    const ne = makeCase({ round: 3, death_tick: 1700, suggestion: { ...C.suggestion, status: "not_enough" } });
    expect(panel([ne])).toContain("Pro ref: too few cases");
  });
});

describe("reference ghost in the replay", () => {
  const G = {
    frames: [1000, 1002], step: 2, seen: 1100, donk: { team: "T" as const, pos: [null, null] }, enemy: { team: "CT" as const, pos: [null, null] },
    kills: [], shots: [], source: "pro" as const, demo_id: "pro-mirage-1", round: 1, outcome: "hold", distance: 1.696,
    kind: "reference" as const, sync: "decision" as const, name: "<b>Bymas</b>", is_donk: false, choice: "hold" as const, wp_delta: 0.2997,
  };

  it("describes where the ghost comes from and how it is synced", () => {
    const t = i18n.getFixedT("en");
    expect(ghostInfo(t, { lang: "en", number: (v: number | null | undefined, d = 0) => (v == null ? "–" : v.toFixed(d)) } as never, G)).toBe(
      "Ghost: <b>Bymas</b> (a pro) · pro-mirage-1 round 1 · hold, win chance +30 pp · distance 1.70 · synced at your decision point",
    );
    expect(ghostLegend(t, G)).toContain("purple marker = your decision point");
    expect(ghostLegend(t, { ...G, kind: "engagement" })).toContain("sync point (enemy first seen)");
  });

  it("follow: names the highlighted player as text, or says they are not in the round", () => {
    const P = makeReplay();
    const html = renderToString(<FollowNote replay={P} sid="2" onStop={noop} />);
    expect(html).not.toContain("<img");
    expect(html).toContain("Following &lt;img src=x onerror=&quot;alert(1)&quot;&gt; (T), highlighted in yellow");
    expect(renderToString(<FollowNote replay={P} sid="99" onStop={noop} />)).toContain("The player to follow (99) is not in this round.");
  });
});
