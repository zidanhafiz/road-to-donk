import i18n from "i18next";
import { renderToString } from "react-dom/server";
import { initReactI18next } from "react-i18next";
import { beforeAll, describe, expect, it } from "vitest";
import { resources } from "../i18n/resources";
import { EVIL, makeReplay } from "../replay/fixture";
import { RadarPlayer } from "../replay/RadarPlayer";
import { EvalBar } from "./EvalBar";
import { makeReview } from "./fixture";
import { MomentsPanel } from "./MomentsPanel";
import { stepTip } from "./text";

beforeAll(async () => {
  await i18n.use(initReactI18next).init({ resources, lng: "en", interpolation: { escapeValue: false } });
});

const R = makeReview();
const noop = () => {};
const OPTIONS = { evalBar: true, moments: true, fog: "reality" as const };

const panel = () =>
  renderToString(<MomentsPanel moments={R.moments} decisiveIdx={2} activeIdx={1} t0={1000} tickRate={64} onSeek={noop} />);

describe("moments panel", () => {
  it("lists each moment with its label, type, clock and win chance change", () => {
    const html = panel();
    expect(html).toContain("Great");
    expect(html).toContain("Blunder");
    expect(html).toContain("Kill");
    expect(html).toContain("Death");
    expect(html).toContain("0:03");
    expect(html).toContain("55% → 70%");
    expect(html).toContain("+15");
    expect(html).toContain("40% → 10%");
    expect(html).toContain("−30");
    expect(html).toContain("decisive");
  });

  it("shows reason and context keys as short labels, and grenades quietly", () => {
    const html = panel();
    expect(html).toContain("crossfire");
    expect(html).toContain("shot while moving");
    expect(html).toContain("you saw first");
    expect(html).toContain("not traded");
    expect(html).toContain("smoke"); // the grenade's type instead of the generic context word
    expect(html).toContain("not judged");
    expect(html.match(/aria-current="true"/g)).toHaveLength(1);
  });

  it("keeps a hostile opponent name as text", () => {
    const html = panel();
    expect(html).not.toContain("<img");
    expect(html).toContain("vs &lt;img src=x");
    expect(EVIL).toContain("<img");
  });

  it("says when a round has no moments", () => {
    const empty = renderToString(<MomentsPanel moments={[]} decisiveIdx={null} activeIdx={null} t0={0} tickRate={64} onSeek={noop} />);
    expect(empty).toContain("No moments in this round.");
  });
});

describe("eval bar", () => {
  it("marks kill, plant and round end steps, the playback position and each moment", () => {
    const html = renderToString(<EvalBar steps={R.steps} moments={R.moments} t0={1000} t1={2000} tick={1500} tickRate={64} onSeek={noop} />);
    expect(html).toContain('d="M0 45 H20 V30 H50 V60 H90 V100 H100"');
    expect(html).toContain("left:50%"); // cursor (and the plant step) at tick 1500
    expect(html).toContain("0:03 · Great · Kill"); // moment marker title
    expect(html).toContain("0:00 · not judged · Grenade");
    expect(html).toContain("??"); // blunder glyph
    expect(html).toContain("Your team&#x27;s chance to win the round over time");
  });

  it("explains a step with its rounded value and the table cell", () => {
    const t = i18n.t.bind(i18n);
    expect(stepTip(t, R.steps[0])).toBe("0:00 · round start · 5v5 · win chance 55% · 640 similar situations in the table");
    expect(stepTip(t, R.steps[2])).toBe("0:07 · bomb planted · 5v4 · win chance 40% · 12 similar situations (coarser match, level 2)");
    expect(stepTip(t, R.steps[3])).toBe("0:14 · round over · 0v2 · win chance 0% · decided");
  });
});

describe("replay with game review", () => {
  it("shows the toggles, the win chance, the eval bar and the moments", () => {
    const fog = { viewer: "1", memory_s: 10, enemies: [{ sid: "2", states: "0123", memory: [[1, 1, 2, 0, 1001]] }] };
    const html = renderToString(
      <RadarPlayer replay={makeReplay({ fog })} review={R} options={OPTIONS} onOptions={noop} />,
    );
    expect(html).toContain("Eval bar");
    expect(html).toContain('aria-pressed="true"');
    expect(html).toMatch(/Win chance.{0,20}<b>55(<!-- -->)?%<\/b>/);
    expect(html).toContain("Reality");
    expect(html).toContain("Your view");
    expect(html).toMatch(/role="radio"[^>]*aria-checked="true"[^>]*>.*?Reality/);
    expect(html).toContain("Moments");
    expect(html).toContain("faded dashed ring = enemy you did not know about then (hindsight)");
  });

  it("disables the fog toggle without fog data and hides what the options turn off", () => {
    const html = renderToString(
      <RadarPlayer replay={makeReplay({ fog: null })} review={R} options={{ evalBar: false, moments: false, fog: "view" }} onOptions={noop} />,
    );
    expect(html).toContain("Fog of war needs visibility data");
    expect((html.match(/disabled=""/g) ?? []).length).toBe(2);
    expect(html).not.toContain("Win chance");
    expect(html).not.toContain("No moments");
    expect(html).not.toContain("Your view: ");
  });

  it("works without a review (other callers)", () => {
    const html = renderToString(<RadarPlayer replay={makeReplay()} />);
    expect(html).not.toContain("Eval bar");
  });
});
