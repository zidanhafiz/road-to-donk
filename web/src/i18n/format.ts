import type { Lang } from "./language";

/** BCP 47 locale per UI language: decides 0.5 vs 0,5 and 4,300 vs 4.300. */
export const LOCALE: Record<Lang, string> = { en: "en-US", id: "id-ID" };

const NONE = "–";
const cache = new Map<string, Intl.NumberFormat>();

function numberFormat(locale: string, digits: number): Intl.NumberFormat {
  const key = `${locale}|${digits}`;
  let f = cache.get(key);
  if (!f) {
    // halfEven = Python's round()/f-strings, so the page shows the same numbers as the Markdown report
    // and the AI coach (62.5 -> 62, not 63)
    f = new Intl.NumberFormat(locale, { minimumFractionDigits: digits, maximumFractionDigits: digits, roundingMode: "halfEven" });
    cache.set(key, f);
  }
  return f;
}

export type Format = ReturnType<typeof makeFormat>;

/** Display formatting for one language. null/undefined/NaN print as an en dash. */
export function makeFormat(lang: Lang) {
  const locale = LOCALE[lang];
  const number = (v: number | null | undefined, digits = 0): string =>
    v == null || !Number.isFinite(v) ? NONE : numberFormat(locale, digits).format(v);
  return {
    lang,
    number,
    /** v is already a percentage (0-100), as the API sends it */
    percent: (v: number | null | undefined, digits = 0) => (v == null ? NONE : `${number(v, digits)}%`),
    ms: (v: number | null | undefined) => (v == null ? NONE : `${number(v)} ms`),
    seconds: (v: number | null | undefined, digits = 1) => number(v, digits),
    money: (v: number | null | undefined) => (v == null ? NONE : `$${number(v)}`),
    /** "YYYY-MM-DD" is a calendar date (no time zone shift); a timestamp is shown as its date in the
     *  viewer's time zone, so a match at 00:30 WIB is on that day, not the UTC day before */
    date: (value: string | null | undefined) => {
      if (!value) return NONE;
      const calendar = value.length <= 10;
      const d = new Date(calendar ? `${value}T00:00:00Z` : value);
      return Number.isNaN(d.getTime())
        ? value
        : new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeZone: calendar ? "UTC" : undefined }).format(d);
    },
    /** a timestamp as date and time in the viewer's time zone */
    dateTime: (iso: string | null | undefined) => {
      if (!iso) return NONE;
      const d = new Date(iso);
      return Number.isNaN(d.getTime()) ? iso : new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short" }).format(d);
    },
  };
}
