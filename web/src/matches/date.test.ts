import { describe, expect, it } from "vitest";
import { fromInput, toInput } from "./date";

describe("datetime-local conversions", () => {
  it("round-trips the time the user typed, in their own zone", () => {
    const iso = fromInput("2026-12-14T21:30");
    expect(iso).toMatch(/^2026-12-14T21:30:00[+-]\d\d:\d\d$/);
    expect(new Date(iso!).getTime()).toBe(new Date("2026-12-14T21:30").getTime()); // same instant
    expect(toInput(iso!)).toBe("2026-12-14T21:30");
  });

  it("shows an API timestamp (UTC) as local input time", () => {
    const utc = "2026-12-14T14:30:00+00:00";
    expect(new Date(fromInput(toInput(utc))!).getTime()).toBe(new Date(utc).getTime());
  });

  it("refuses empty or broken values", () => {
    expect(fromInput("")).toBeNull();
    expect(fromInput("not a date")).toBeNull();
    expect(toInput("nope")).toBe("");
  });
});
