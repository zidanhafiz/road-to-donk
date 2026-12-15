import i18next from "i18next";
import { beforeAll, describe, expect, it } from "vitest";
import { type DeathFacts, deathNote } from "./deathNote";
import { makeFormat } from "./format";
import { resources } from "./resources";

const i18n = i18next.createInstance();
beforeAll(async () => {
  await i18n.init({ resources, lng: "en", interpolation: { escapeValue: false } });
});

function note(lang: "en" | "id", f: DeathFacts, killType = "enemy") {
  return deathNote(f, killType, i18n.getFixedT(lang), makeFormat(lang));
}

// Same cases as tests/test_match_report.py (Python note_text), in both UI languages
const tagged: DeathFacts = {
  saw_first_s: 0.55, last_shot_speed: 144, last_shot_weapon: "ak47", crossfire_viewers: 2,
  flashed_by: "team", teammates_alive: 3,
};

describe("deathNote", () => {
  it("builds the note from the facts in the UI language", () => {
    expect(note("id", tagged)).toBe(
      "kamu lihat 0,55 dtk lebih dulu; tembakan terakhir 144 u/s (ak47); 2 musuh melihatmu; " +
        "kena flash rekan; tidak di-trade (3 rekan hidup)",
    );
    expect(note("en", tagged)).toBe(
      "you saw them 0.55 s first; last shot at 144 u/s (ak47); 2 enemies saw you; " +
        "flashed by a teammate; not traded (3 teammates alive)",
    );
  });

  it("covers an unseen killer, untagged deaths and other kill types", () => {
    expect(note("id", { killer_never_seen: true, killer_watched_s: 2 })).toBe(
      "pembunuh tidak pernah terlihat (dia melihatmu 2,0 dtk)",
    );
    expect(note("en", {})).toBe("lost the duel without a tag (check aim/position in the demo)");
    expect(note("en", {}, "world")).toBe("killed by the world (fall, bomb)");
    expect(note("id", {}, "suicide")).toBe("bunuh diri");
    expect(note("en", {}, "something_new")).toBe("something_new"); // unknown value: shown as is
    expect(note("en", { seen_first_s: 0.2 })).toBe("they saw you 0.20 s first");
  });
});
