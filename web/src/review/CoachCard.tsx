import { ChevronsRight, GraduationCap, Play, SkipBack, SkipForward, Users, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import { translated } from "../i18n/deathNote";
import { Delta } from "../ui";
import { type Moment, deltaText, displayPct, mmss } from "./model";
import { LabelBadge } from "./MomentsPanel";
import s from "./review.module.css";
import { ReviewText } from "./ReviewText";

export interface CoachNav {
  onContinue: () => void;
  /** undefined: no stop in that direction / no next round */
  onPrev?: () => void;
  onNext?: () => void;
  onNextRound?: () => void;
  onClose: () => void;
}

/**
 * Coaching card at a stop: the moment's label, what the player did (G7 sentences, hindsight in its own
 * box), an empty marked place for similar situations (G5 references, later), and the navigation.
 * The keyboard shortcuts are in the buttons' titles (and the coaching toggle's tooltip).
 */
export function CoachCard({ moment: m, n, total, nav }: { moment: Moment; n: number; total: number; nav: CoachNav }) {
  const { t } = useTranslation();
  const wp = m.wp_before != null && m.wp_after != null;
  const d = wp ? displayPct(m.wp_after!) - displayPct(m.wp_before!) : 0;
  return (
    <section className={s.card} aria-label={t("gameReview.coachAria")} aria-live="polite">
      <h2 className={s.cardHead}>
        <GraduationCap size={16} aria-hidden />
        <LabelBadge m={m} />
        {translated(t, `gameReview.type.${m.type}`, m.type)}
        <button type="button" className={s.cardClose} title={t("gameReview.closeTitle")} aria-label={t("gameReview.close")} onClick={nav.onClose}>
          <X size={16} aria-hidden />
        </button>
      </h2>
      <div className={s.cardMeta}>
        <span>{mmss(m.clock_s)}</span>
        {m.opponent && <span className={s.vs}>{t("gameReview.vs", { name: m.opponent })}</span>}
        {wp && (
          <span className={s.wp}>
            {t("gameReview.wpChange", { before: displayPct(m.wp_before!), after: displayPct(m.wp_after!) })}{" "}
            <Delta tone={d > 0 ? "better" : d < 0 ? "worse" : undefined}>{deltaText(m.wp_before!, m.wp_after!)}</Delta>
          </span>
        )}
        <span className={s.count}>{t("gameReview.stopOf", { n, total })}</span>
      </div>
      <div className={s.section}>
        <h3 className={s.sectionHead}>{t("gameReview.whatYouDid")}</h3>
        <ReviewText items={m.text} />
      </div>
      <div className={s.section} data-slot="references">
        <h3 className={s.sectionHead}>
          <Users size={12} aria-hidden /> {t("gameReview.similar")}
        </h3>
        <p className={s.slot}>{t("gameReview.similarSoon")}</p>
      </div>
      <div className={s.actions}>
        <button type="button" className={s.primary} title={t("gameReview.continueTitle")} onClick={nav.onContinue}>
          <Play size={14} aria-hidden />
          {t("gameReview.continue")}
        </button>
        <button type="button" title={t("gameReview.prevMomentTitle")} disabled={!nav.onPrev} onClick={nav.onPrev}>
          <SkipBack size={14} aria-hidden />
          {t("gameReview.prevMoment")}
        </button>
        <button type="button" title={t("gameReview.nextMomentTitle")} disabled={!nav.onNext} onClick={nav.onNext}>
          <SkipForward size={14} aria-hidden />
          {t("gameReview.nextMoment")}
        </button>
        <button type="button" title={t("gameReview.nextRoundTitle")} disabled={!nav.onNextRound} onClick={nav.onNextRound}>
          <ChevronsRight size={14} aria-hidden />
          {t("gameReview.nextRound")}
        </button>
      </div>
    </section>
  );
}
