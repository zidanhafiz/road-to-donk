/** Conversions between an API timestamp and the value of an `<input type="datetime-local">`. */

const pad = (n: number) => String(n).padStart(2, "0");

/** CS2 release: the earliest start time the API accepts (match_dates.EARLIEST). */
export const EARLIEST_INPUT = "2023-09-27T00:00";

/** A Date as "YYYY-MM-DDTHH:mm" in the viewer's time zone (the input's format). */
export function inputValue(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** An API timestamp (ISO, any zone) as the input's local value; "" when it cannot be read. */
export function toInput(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "" : inputValue(d);
}

/** The input's local value as ISO 8601 with the viewer's offset ("2026-12-14T21:30:00+07:00"):
 *  the API needs the zone, and the offset keeps the time as the user typed it. null when empty or invalid. */
export function fromInput(value: string): string | null {
  const d = new Date(value); // "YYYY-MM-DDTHH:mm" without a zone is read as local time
  if (!value || Number.isNaN(d.getTime())) return null;
  const off = -d.getTimezoneOffset();
  const sign = off >= 0 ? "+" : "-";
  return `${inputValue(d)}:00${sign}${pad(Math.floor(Math.abs(off) / 60))}:${pad(Math.abs(off) % 60)}`;
}
