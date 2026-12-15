import { describe, expect, it } from "vitest";
import { pickLanguage } from "./language";

describe("pickLanguage", () => {
  it("prefers ?lang=, then the saved choice, then English", () => {
    expect(pickLanguage("?lang=id", "en")).toBe("id");
    expect(pickLanguage("?x=1", "id")).toBe("id");
    expect(pickLanguage("", null)).toBe("en");
  });

  it("ignores unknown values", () => {
    expect(pickLanguage("?lang=fr", null)).toBe("en");
    expect(pickLanguage("?lang=fr", "de")).toBe("en");
    expect(pickLanguage("?lang=", "id")).toBe("id");
  });
});
