import { Flag, Play, Target, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import type { RoundReview } from "./model";
import s from "./review.module.css";
import { ReviewText } from "./ReviewText";

/**
 * Round card (G7 texts from the API): side, buy, result, the decisive moment and how the round went.
 * Shown when a round starts (unless ?card=0) and from the toolbar; it can be closed.
 */
export function RoundCard({
  review,
  onClose,
  onPlay,
  onWatchDecisive,
}: {
  review: RoundReview;
  onClose: () => void;
  /** close the card and play */
  onPlay: () => void;
  /** jump to the decisive moment and play; left out when the round has none */
  onWatchDecisive?: () => void;
}) {
  const { t } = useTranslation();
  return (
    <section className={s.card} aria-label={t("gameReview.roundCardAria", { round: review.round })}>
      <h2 className={s.cardHead}>
        <Flag size={16} aria-hidden />
        {t("gameReview.roundCard")}
        <button type="button" className={s.cardClose} title={t("gameReview.closeTitle")} aria-label={t("gameReview.close")} onClick={onClose}>
          <X size={16} aria-hidden />
        </button>
      </h2>
      <ReviewText items={review.card} className={s.roundText} />
      <div className={s.actions}>
        <button type="button" className={s.primary} title={t("gameReview.playRoundTitle")} onClick={onPlay}>
          <Play size={14} aria-hidden />
          {t("gameReview.playRound")}
        </button>
        {onWatchDecisive && (
          <button type="button" title={t("gameReview.watchDecisiveTitle")} onClick={onWatchDecisive}>
            <Target size={14} aria-hidden />
            {t("gameReview.watchDecisive")}
          </button>
        )}
      </div>
    </section>
  );
}
