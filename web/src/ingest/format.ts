import { type Format, LOCALE } from "../i18n/format";

const MB = 1024 ** 2;
const GB = 1024 ** 3;

/** "292 MB", "8.5 MB", "1.2 GB", "12 KB" (binary units, like Explorer), with the language's separators. */
export function fileSize(fmt: Format, bytes: number): string {
  if (bytes >= GB) return `${fmt.number(bytes / GB, 1)} GB`;
  if (bytes < MB) return `${fmt.number(Math.max(1, Math.ceil(bytes / 1024)))} KB`;
  const mb = bytes / MB;
  return `${fmt.number(mb, mb < 10 ? 1 : 0)} MB`;
}

/** Local wall-clock time of an ISO timestamp ("19:23:05"), or the raw text if it does not parse. */
export function clockTime(fmt: Format, iso: string | null | undefined): string {
  if (!iso) return fmt.number(null);
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : new Intl.DateTimeFormat(LOCALE[fmt.lang], { timeStyle: "medium" }).format(d);
}
