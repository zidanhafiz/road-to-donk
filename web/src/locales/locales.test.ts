import { describe, expect, it } from "vitest";
import en from "./en.json";
import id from "./id.json";

type Tree = { [k: string]: string | Tree };

function flatten(tree: Tree, prefix = ""): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [k, v] of Object.entries(tree)) {
    const key = prefix ? `${prefix}.${k}` : k;
    if (typeof v === "string") out[key] = v;
    else Object.assign(out, flatten(v, key));
  }
  return out;
}

const vars = (s: string) => [...s.matchAll(/\{\{\s*(\w+)/g)].map((m) => m[1]).sort();

const locales = { en: flatten(en), id: flatten(id) };

describe("translation files", () => {
  it("have the same keys in English and Indonesian", () => {
    const missingInId = Object.keys(locales.en).filter((k) => !(k in locales.id));
    const missingInEn = Object.keys(locales.id).filter((k) => !(k in locales.en));
    expect({ missingInId, missingInEn }).toEqual({ missingInId: [], missingInEn: [] });
  });

  it("use the same {{placeholders}} in both languages", () => {
    const differ = Object.keys(locales.en).filter((k) => vars(locales.en[k]).join() !== vars(locales.id[k] ?? "").join());
    expect(differ).toEqual([]);
  });

  it("have no empty texts", () => {
    for (const [lang, flat] of Object.entries(locales)) {
      expect(Object.entries(flat).filter(([, v]) => !v.trim()).map(([k]) => `${lang}:${k}`)).toEqual([]);
    }
  });
});
