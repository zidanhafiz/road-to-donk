import { useTranslation } from "react-i18next";
import { useParams } from "react-router";
import { useReplay } from "../api/queries";
import { RadarPlayer } from "../replay/RadarPlayer";

/** Radar replay of one round. Pickers for match, round and ghost donk follow in Phase 6.3 step 3. */
export function Replay() {
  const { t } = useTranslation();
  const { demoId, round } = useParams();
  const roundNum = round != null && /^\d+$/.test(round) ? Number(round) : undefined;
  const q = useReplay(demoId, roundNum);
  return (
    <section>
      <h1>{t("nav.replay")}</h1>
      {!demoId || roundNum == null ? null : q.isPending ? (
        <p>{t("common.loading")}</p>
      ) : q.isError ? (
        <p role="alert">{t("common.error", { message: q.error.message })}</p>
      ) : (
        <>
          <RadarPlayer replay={q.data} />
          <p style={{ color: "var(--ink-2)", fontSize: 13 }}>{t("replay.help")}</p>
        </>
      )}
    </section>
  );
}
