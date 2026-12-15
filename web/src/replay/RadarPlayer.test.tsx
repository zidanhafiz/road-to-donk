import i18n from "i18next";
import { renderToString } from "react-dom/server";
import { initReactI18next } from "react-i18next";
import { beforeAll, describe, expect, it } from "vitest";
import { resources } from "../i18n/resources";
import { EVIL, makeReplay } from "./fixture";
import { RadarPlayer } from "./RadarPlayer";

beforeAll(async () => {
  await i18n.use(initReactI18next).init({ resources, lng: "en", interpolation: { escapeValue: false } });
});

describe("RadarPlayer markup", () => {
  it("keeps a hostile player name as text in the timeline marker titles", () => {
    const html = renderToString(<RadarPlayer replay={makeReplay()} />);
    expect(html).not.toContain("<img");
    expect(html).toContain("&lt;img src=x onerror=&quot;alert(1)&quot;&gt; → jkowi (ak47) · Saw first, lost the duel");
    expect(EVIL).toContain("<img"); // the fixture really is hostile
  });

  it("shows round, clock, the goto command and the ghost line", () => {
    const ghost = { seen: 1500, source: "pro", demo_id: "abc", round: 7, outcome: "win", distance: 1.234,
      frames: [], step: 4, donk: { team: "T", pos: [] }, enemy: { team: "CT", pos: [] }, kills: [], shots: [] };
    const html = renderToString(<RadarPlayer replay={makeReplay({ start: 1064, ghost: ghost as never })} />);
    expect(html).toContain("demo_gototick 1064");
    expect(html).toContain("0:01");
    expect(html).toContain("Ghost: donk (tournament) · abc round 7 · donk won · distance 1.23");
    expect(html).toContain("Sync point");
  });
});
