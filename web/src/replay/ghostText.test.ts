import i18n from "i18next";
import { beforeAll, describe, expect, it } from "vitest";
import { makeFormat } from "../i18n/format";
import { resources } from "../i18n/resources";
import { type GhostOption, ghostOptionLabel, groupByEngagement, situation, util } from "./ghostText";

const id = i18n.createInstance();
const en = i18n.createInstance();
beforeAll(async () => {
  await id.init({ resources, lng: "id", interpolation: { escapeValue: false } });
  await en.init({ resources, lng: "en", interpolation: { escapeValue: false } });
});

const row = (over: Partial<GhostOption>) => ({ ...over }) as GhostOption;

describe("ghost picker labels", () => {
  it("say the same as Python's ghost.fmt_situation / fmt_util in Indonesian", () => {
    const fmt = makeFormat("id");
    expect(situation(id.t, fmt, 4300, 1)).toBe("tim $4.300, post-plant");
    expect(situation(id.t, fmt, null, 0)).toBe("tim ?");
    expect(util(id.t, row({ util_smoke: 1, util_flash: 2, util_fire: 1 }))).toBe("util S F2 M");
    expect(util(id.t, row({}))).toBe("tanpa util");
    expect(util(id.t, row({ ghost_util_he: 3 }), "ghost_")).toBe("util H3");
  });

  it("are translated in English", () => {
    const fmt = makeFormat("en");
    expect(situation(en.t, fmt, 4300, 1)).toBe("team $4,300, post-plant");
    const r = row({ rank: 2, ghost_outcome: "win", distance: 3.14, ghost_team_equip: null, ghost_bomb_planted: 0 });
    expect(ghostOptionLabel(en.t, fmt, r)).toBe("#2 won (distance 3.1, team ?, no util)");
  });

  it("groups options per engagement, nearest first", () => {
    const rows = [row({ query_id: "a", rank: 2 }), row({ query_id: "b", rank: 1 }), row({ query_id: "a", rank: 1 })];
    expect(groupByEngagement(rows).map((g) => [g.query, g.first.rank, g.options.map((o) => o.rank)])).toEqual([
      ["a", 1, [1, 2]],
      ["b", 1, [1]],
    ]);
  });
});
