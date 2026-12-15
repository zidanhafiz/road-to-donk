import i18next from "i18next";
import { beforeAll, describe, expect, it } from "vitest";
import { makeFormat } from "../i18n/format";
import en from "../locales/review/en.json";
import id from "../locales/review/id.json";
import { REVIEW_NS, renderReviewItem } from "./renderReview";

// The `review` namespace: Game Review templates keyed by the API's stable keys (Python registry:
// review_text.TEMPLATES, checked against these files in tests/test_review_text.py).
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

const NESTED_ENUM = /\$t\(enum\.(\w+)\.\{\{(\w+)\}\}\)/g;
const vars = (s: string) => [...s.matchAll(/\{\{\s*(\w+)\s*\}\}/g)].map((m) => m[1]).sort();
const nested = (s: string) => [...s.matchAll(NESTED_ENUM)].map((m) => `${m[1]}:${m[2]}`).sort();

const trees = { en: en as Tree, id: id as Tree };
const flat = { en: flatten(trees.en), id: flatten(trees.id) };
// Text keys: everything but enum words and frontend labels
const textKeys = Object.keys(flat.en).filter((k) => !k.startsWith("enum.") && !k.startsWith("ui."));

/** Sample params for a template: enum params take every value of their group, numbers a fixed one. */
function sampleParams(template: string): Record<string, number | string>[] {
  const enums = new Map([...template.matchAll(NESTED_ENUM)].map((m) => [m[2], m[1]]));
  const base: Record<string, number | string> = {};
  for (const v of vars(template)) if (!enums.has(v)) base[v] = v.endsWith("_pp") ? -7 : 1234;
  const out = [base];
  for (const [param, group] of enums) {
    const values = Object.keys((trees.en.enum as Tree)[group] as Tree);
    out.splice(0, out.length, ...out.flatMap((p) => values.map((v) => ({ ...p, [param]: v }))));
  }
  return out;
}

const i18n = i18next.createInstance();
beforeAll(async () => {
  await i18n.init({
    resources: { en: { review: en }, id: { review: id } },
    lng: "en",
    ns: [REVIEW_NS],
    interpolation: { escapeValue: false },
  });
});

describe("review namespace", () => {
  it("has the same keys in English and Indonesian", () => {
    const missingInId = Object.keys(flat.en).filter((k) => !(k in flat.id));
    const missingInEn = Object.keys(flat.id).filter((k) => !(k in flat.en));
    expect({ missingInId, missingInEn }).toEqual({ missingInId: [], missingInEn: [] });
  });

  it("uses the same placeholders and enum words per key in both languages", () => {
    const differ = Object.keys(flat.en).filter(
      (k) => vars(flat.en[k]).join() !== vars(flat.id[k] ?? "").join() || nested(flat.en[k]).join() !== nested(flat.id[k] ?? "").join(),
    );
    expect(differ).toEqual([]);
  });

  it("nests only existing enum groups", () => {
    const groups = Object.keys(trees.en.enum as Tree);
    const unknown = textKeys.flatMap((k) => nested(flat.en[k]).map((g) => g.split(":")[0])).filter((g) => !groups.includes(g));
    expect(unknown).toEqual([]);
  });

  it("has no empty text and no number written into a template", () => {
    for (const lang of ["en", "id"] as const) {
      const bad = Object.entries(flat[lang]).filter(([, v]) => !v.trim() || /\d/.test(v.replace(/\{\{\s*\w+\s*\}\}/g, "")));
      expect(bad.map(([k]) => `${lang}:${k}`)).toEqual([]);
    }
  });

  it("renders every key with sample params, leaving nothing unfilled", () => {
    for (const lang of ["en", "id"] as const) {
      const t = i18n.getFixedT(lang, REVIEW_NS);
      const fmt = makeFormat(lang);
      const bad: string[] = [];
      for (const key of textKeys) {
        for (const params of sampleParams(flat[lang][key])) {
          const text = renderReviewItem(t, fmt, { key, params, hindsight: false });
          if (/\{\{|\$t\(|enum\.|^[\w.]+$/.test(text) || text === key) bad.push(`${lang}:${key}: ${text}`);
        }
      }
      expect(bad).toEqual([]);
    }
  });
});
