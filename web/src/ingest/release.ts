import type { Schemas } from "../api/client";

/** The FACEIT match room of a match id: its demo stays downloadable there for about 60 days. */
export const faceitRoom = (matchId: string) => `https://www.faceit.com/en/cs2/room/${matchId}`;

/** Files and size a release deletes now: analyzed demos plus archives whose maps all are analyzed. */
export function releaseSummary(s: Schemas["StorageState"]): { demos: number; archives: number; bytes: number } {
  return { demos: s.releasable.count, archives: s.archives.filter((a) => a.releasable).length, bytes: s.release_bytes };
}
