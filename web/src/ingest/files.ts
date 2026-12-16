/** Client-side checks for demo uploads; they mirror the API's rules (api/routes/ingest.py). */

/** The API refuses bigger files (MAX_UPLOAD_BYTES). */
export const MAX_UPLOAD_BYTES = 2 * 1024 ** 3;

/** Same as the API's DEMO_NAME: letters, digits, _ space . ( ) + -, ending in .dem, .dem.zst or .rar (HLTV archive). */
const DEMO_NAME = /^[\p{L}\p{N}_ .()+-]+\.(dem(\.zst)?|rar)$/u;

/** What the file picker offers; the name check below is the real filter. */
export const ACCEPT = ".dem,.zst,.rar";

/** already_analyzed comes from the API only: the demo (or every map of the archive) is analyzed and its file deleted. */
export type RefusalReason = "bad_name" | "exists" | "too_large" | "already_analyzed";

export interface Refused {
  name: string;
  reason: RefusalReason;
}

/** Why the API would refuse this file before saving it, or null when it looks fine. */
export function checkDemoFile(name: string, size: number): RefusalReason | null {
  if (!DEMO_NAME.test(name) || name.startsWith(".")) return "bad_name";
  if (size > MAX_UPLOAD_BYTES) return "too_large";
  return null;
}

/** Split picked files into the ones to upload and the ones refused here, without a request. */
export function splitUpload<F extends { name: string; size: number }>(files: readonly F[]): { ok: F[]; refused: Refused[] } {
  const ok: F[] = [];
  const refused: Refused[] = [];
  for (const f of files) {
    const reason = checkDemoFile(f.name, f.size);
    if (reason) refused.push({ name: f.name, reason });
    else ok.push(f);
  }
  return { ok, refused };
}

/** "pro" (tournament, HLTV) for demos under demos/pro/, else "faceit": the folder the user put it in. */
export function sourceOfPath(path: string): "faceit" | "pro" {
  return /^demos\/pro\//.test(path.replace(/\\/g, "/")) ? "pro" : "faceit";
}
