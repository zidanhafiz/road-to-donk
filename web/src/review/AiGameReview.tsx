import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useAiSettings } from "../api/queries";
import type { Player } from "../match/helpers";
import { SelectField } from "../ui";
import { ui } from "../ui/helpers";
import { type AiMode, allows } from "./ai";
import { AiSettings } from "./AiSettings";
import { AiSummary } from "./AiSummary";
import s from "./ai.module.css";
import { ExplainRound } from "./ExplainRound";

/**
 * The "AI Game Review" section of the Review match page (Phase 7 G8). AI off (the default): only a
 * hint that it exists, with the settings folded away. Otherwise the match summary and, in
 * round_on_demand, "Explain this round" for a picked round. Every new result is a confirmed paid call.
 */
export function AiGameReviewView({ mode, demoId, player, rounds }: { mode: AiMode; demoId: string; player?: Player; rounds: readonly number[] }) {
  const { t, i18n } = useTranslation();
  const [round, setRound] = useState<number | undefined>(rounds[0]);
  const settings = (
    <details className={s.settingsBox} open={mode !== "off"}>
      <summary>{t("aiReview.settings")}</summary>
      <AiSettings />
    </details>
  );
  if (mode === "off") {
    return (
      <div className={s.ai}>
        <p className={ui.muted}>{t("aiReview.offHint")}</p>
        {settings}
      </div>
    );
  }
  return (
    <div className={s.ai}>
      {settings}
      <h3>{t("aiReview.summaryTitle")}</h3>
      <AiSummary demoId={demoId} player={player} />
      <h3>{t("aiReview.explainTitle")}</h3>
      {allows(mode, "round_on_demand") && round != null ? (
        <>
          <div className={s.roundPick}>
            <SelectField label={t("aiReview.pickRound")} value={round} onChange={(v) => setRound(Number(v))} width={140}>
              {rounds.map((r) => (
                <option key={r} value={r}>
                  {t("aiReview.roundRef", { round: r })}
                </option>
              ))}
            </SelectField>
          </div>
          <ExplainRound key={`${demoId}|${round}|${i18n.language}`} demoId={demoId} round={round} player={player} />
        </>
      ) : (
        <p className={ui.caption}>{t("aiReview.roundLocked")}</p>
      )}
    </div>
  );
}

export function AiGameReview({ demoId, player, rounds }: { demoId: string; player?: Player; rounds: readonly number[] }) {
  const q = useAiSettings();
  return <AiGameReviewView mode={q.data?.mode ?? "off"} demoId={demoId} player={player} rounds={rounds} />;
}
