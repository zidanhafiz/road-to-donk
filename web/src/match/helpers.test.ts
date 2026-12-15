import i18n from "i18next";
import { beforeAll, describe, expect, it } from "vitest";
import { ApiError, type Schemas } from "../api/client";
import { makeFormat } from "../i18n/format";
import { resources } from "../i18n/resources";
import { coachError, dateTime, deathNumber, isPlayer, killerText, localizeCost, matchHref, paragraphs, replayHref, wpPct } from "./helpers";

const t = i18n.t.bind(i18n);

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

describe("localizeCost", () => {
  it("writes the API's Indonesian-formatted price in the UI language", () => {
    expect(localizeCost("±$0,03", makeFormat("en"))).toBe("±$0.03");
    expect(localizeCost("±$0,03", makeFormat("id"))).toBe("±$0,03");
    expect(localizeCost("±$0,003", makeFormat("en"))).toBe("±$0.003");
    expect(localizeCost("$1.5 per match", makeFormat("id"))).toBe("$1,5 per match");
    expect(localizeCost("$2", makeFormat("en"))).toBe("$2");
  });

  it("leaves a hint without a number alone", () => {
    expect(localizeCost("paid", makeFormat("en"))).toBe("paid");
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

describe("coachError", () => {
  it("explains each failure of the paid request", () => {
    expect(coachError(new ApiError(409, "LLM_API_KEY is not set in .env"), t)).toBe(
      "Could not create the review: LLM_API_KEY is not set in .env.",
    );
    expect(coachError(new ApiError(409, "a review is already being made"), t)).toMatch(/already being made/);
    expect(coachError(new ApiError(502, "APIError: overloaded"), t)).toBe(
      "Could not create the review: the Claude API call failed (APIError: overloaded).",
    );
    expect(coachError(new ApiError(404, "unknown demo"), t)).toBe("Could not create the review (HTTP 404): unknown demo");
    expect(coachError(new Error("offline"), t)).toBe("Could not create the review (HTTP -): offline");
  });
});

describe("paragraphs", () => {
  it("splits on blank lines and drops empty ones", () => {
    expect(paragraphs("a\nb\n\n  c  \n\n\n")).toEqual(["a\nb", "c"]);
    expect(paragraphs("")).toEqual([]);
  });
});

describe("win probability", () => {
  it("rounds to 5% like the report (halves up)", () => {
    expect([0, 0.024, 0.026, 0.474, 0.99, 1].map(wpPct)).toEqual([0, 0, 5, 45, 100, 100]);
    expect(wpPct(null)).toBeNull();
  });

  it("maps the coach's death number to the page's cost number", () => {
    const d = (rank: number, cost_rank: number) => ({ rank, cost_rank }) as Schemas["Death"];
    const deaths = [d(3, 1), d(1, 2), d(2, 3)];
    expect([1, 2, 3, 9].map((n) => deathNumber(deaths, n))).toEqual([2, 3, 1, 9]);
  });
});
