import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const read = (f: string) => readFileSync(new URL(f, import.meta.url), "utf8").replace(/\r\n/g, "\n");

describe("generated API types", () => {
  it("were generated from the current openapi.json (else run: npm run gen:api)", () => {
    const hash = createHash("sha256").update(read("./openapi.json")).digest("hex");
    const header = read("./schema.d.ts").split("\n", 1)[0];
    expect(header).toBe(`// openapi.json sha256: ${hash}`);
  });
});
