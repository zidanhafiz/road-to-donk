import { describe, expect, it } from "vitest";
import { makeFormat } from "./format";

const en = makeFormat("en");
const id = makeFormat("id");

describe("makeFormat", () => {
  it("uses the locale's decimal and thousands separators", () => {
    expect(en.number(0.5, 1)).toBe("0.5");
    expect(id.number(0.5, 1)).toBe("0,5");
    expect(en.number(4300)).toBe("4,300");
    expect(id.number(4300)).toBe("4.300");
    expect(en.money(4300)).toBe("$4,300");
    expect(id.money(4300)).toBe("$4.300");
  });

  it("prints missing values as a dash", () => {
    for (const f of [en, id]) {
      expect(f.number(null)).toBe("–");
      expect(f.number(Number.NaN)).toBe("–");
      expect(f.percent(undefined)).toBe("–");
      expect(f.ms(null)).toBe("–");
      expect(f.date(null)).toBe("–");
    }
  });

  it("formats units and percentages that are already 0-100", () => {
    expect(en.percent(57)).toBe("57%");
    expect(id.percent(57.5, 1)).toBe("57,5%");
    expect(en.ms(516)).toBe("516 ms");
    expect(en.ms(1516)).toBe("1,516 ms");
  });

  it("formats calendar dates without a time zone shift", () => {
    expect(en.date("2026-12-15")).toBe("Dec 15, 2026");
    expect(id.date("2026-12-15")).toBe("15 Des 2026");
  });

  it("shows a timestamp in the viewer's time zone, not the UTC day", () => {
    expect(en.date("2026-12-15T12:00:00Z")).toBe("Dec 15, 2026");
    // 17:30 UTC is already the next day east of UTC+6:30 (WIB): the local day is shown
    const late = "2026-12-14T17:30:00+00:00";
    const local = new Intl.DateTimeFormat("en-US", { dateStyle: "medium" }).format(new Date(late));
    expect(en.date(late)).toBe(local);
    expect(en.dateTime(late)).toBe(new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeStyle: "short" }).format(new Date(late)));
    expect(en.dateTime(null)).toBe("–");
  });

  it("rounds ties to even, like Python, so the page agrees with the report and the coach", () => {
    // Python: f"{62.5:.0f}" == "62", f"{63.5:.0f}" == "64", f"{0.125:.2f}" == "0.12"
    expect(en.number(62.5)).toBe("62");
    expect(en.number(63.5)).toBe("64");
    expect(en.number(-62.5)).toBe("-62");
    expect(en.ms(468.75)).toBe("469 ms");
    expect(id.number(2.25, 1)).toBe("2,2");
  });
});
