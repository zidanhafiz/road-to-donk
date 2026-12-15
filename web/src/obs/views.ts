// What the OBS chart views show, decided from the data and the URL. No UI here.
import { type DonkReference, type EloPoint, type ProgressRow, deathTags, pickTag } from "../stats/progress";

/**
 * Charts of /obs/progress besides the main metric: the death-cause chart only when ?tag= is given
 * (an unknown tag falls back to the first, as on the Progress page), Elo only when snapshots exist.
 */
export function progressContent(rows: ProgressRow[], donk: DonkReference | null, tagParam: string | null, elo: EloPoint[]) {
  const tag = tagParam ? pickTag(deathTags(rows, donk), tagParam) : undefined;
  return { tag, elo: elo.length ? elo : null, secondary: (tag ? 1 : 0) + (elo.length ? 1 : 0) };
}
