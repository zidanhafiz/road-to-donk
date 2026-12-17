import i18n from "i18next";
import { beforeAll, describe, expect, it } from "vitest";
import { makeFormat } from "../i18n/format";
import { resources } from "../i18n/resources";
import { dateTime, isPlayer, killerText, matchHref, replayHref, wpPct } from "./helpers";

beforeAll(async () => {
  await i18n.init({ resources, lng: "en", interpolation: { escapeValue: false } });
});

describe("links", () => {
  it("opens the radar replay at a tick, adding the player only when it is not the default", () => {
    expect(replayHref("ad978595", 12, 83909, "jkowi")).toBe("/replay/ad978595/12?t=83909");
    expect(replayHref("ad978595", 3, 100.4, "donk")).toBe("/replay/ad978595/3?t=100&player=donk");
  });

  it("carries ?lang= over (OBS views pass it and it is not saved)", () => {
    expect(replayHref("abc", 1, 5, "jkowi", "id")).toBe("/replay/abc/1?t=5&lang=id");
    expect(matchHref("abc", "jkowi", null)).toBe("/match/abc");
    expect(matchHref("abc", "donk", "id")).toBe("/match/abc?player=donk&lang=id");
  });

  it("escapes the demo id in the path", () => {
    expect(matchHref("a/b?c", "jkowi")).toBe("/match/a%2Fb%3Fc");
  });

  it("accepts only known players", () => {
    expect(isPlayer("donk")).toBe(true);
    expect(isPlayer("<script>")).toBe(false);
    expect(isPlayer(null)).toBe(false);
  });
});

describe("killerText", () => {
  it("matches the Streamlit wording", () => {
    expect(killerText("M1kishima", "awp", false)).toBe("M1kishima (awp)");
    expect(killerText("x", "ak47", true)).toBe("x (ak47, HS)");
    expect(killerText(null, "world", null)).toBe("(world)");
    expect(killerText(null, null, null)).toBe("(?)");
  });
});

describe("dateTime", () => {
  it("formats a timestamp per locale and passes junk through", () => {
    const en = dateTime("2026-12-15T07:49:11+00:00", makeFormat("en"));
    expect(en).toMatch(/Dec 15, 2026/);
    expect(dateTime("2026-12-15T07:49:11+00:00", makeFormat("id"))).toMatch(/15 Des 2026/);
    expect(dateTime("not a date", makeFormat("en"))).toBe("not a date");
  });
});

describe("win probability", () => {
  it("rounds to 5% like the report (halves up)", () => {
    expect([0, 0.024, 0.026, 0.474, 0.99, 1].map(wpPct)).toEqual([0, 0, 5, 45, 100, 100]);
    expect(wpPct(null)).toBeNull();
  });
});
