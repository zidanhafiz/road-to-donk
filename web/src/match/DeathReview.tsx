import { Compass, LoaderCircle, ShieldAlert } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import type { Schemas } from "../api/client";
import { translated } from "../i18n/deathNote";
import { useFormat } from "../i18n/useFormat";
import { LABEL_STYLE, type MomentLabel } from "../review/model";
import { ExampleButtons } from "../review/References";
import { ReviewText } from "../review/ReviewText";
import { StatTile } from "../ui";
import { cx, ui } from "../ui/helpers";
import { type Player, decisionHref } from "./helpers";
import s from "./deathReview.module.css";

type Death = Schemas["Death"];
type Summary = Schemas["DeathSummary"];

/** Where links from a death point (MatchSections LinkCtx, with the match's tick rate). */
export interface DeathLinkCtx {
  demoId: string;
  player: Player;
  lang?: string | null;
  tickRate?: number;
}

/** The G3 label of a death: glyph in the label's color plus its name (color is never the only cue). */
export function DeathLabel({ label }: { label: MomentLabel }) {
  const { t } = useTranslation();
  const st = LABEL_STYLE[label];
  return (
    <span className={s.label} style={{ color: st.color, borderColor: st.color }} title={t("references.labelTitle")}>
      <b aria-hidden>{st.glyph}</b>
      {translated(t, `gameReview.label.${label}`, label)}
    </span>
  );
}

/**
 * G9b, under a death's note: what usually worked in similar situations of pros and donk (one line, or
 * why there is no suggestion), a link to the replay at the decision point, and the examples as ghosts.
 * `loading`: the references are still being fetched (built), so a death by an enemy shows a small
 * placeholder until they arrive.
 */
export function DeathReference({ d, ctx, loading = false }: { d: Death; ctx: DeathLinkCtx; loading?: boolean }) {
  const { t } = useTranslation();
  const ref = d.reference;
  if (!ref) {
    if (!loading || d.kill_type !== "enemy") return null;
    return (
      <div className={cx(s.ref, s.refLine)} role="status">
        <span className={s.refHead}>{t("references.proRef")}</span>
        <span className={cx(s.refText, ui.muted)}>
          <LoaderCircle size={13} aria-hidden className={ui.spin} /> {t("references.loadingShort")}
        </span>
      </div>
    );
  }
  return (
    <div className={s.ref}>
      <div className={s.refLine}>
        <span className={s.refHead}>{t("references.proRef")}</span>
        <ReviewText items={ref.text} className={s.refText} />
      </div>
      <div className={s.refActions}>
        <Link className={cx(ui.button, s.decision)} to={decisionHref(ctx, d, ref.decision_tick)} title={t("references.decisionTitle")}>
          <Compass size={14} aria-hidden />
          {t("references.decision")}
        </Link>
        <ExampleButtons examples={ref.examples} map={ref.map} hrefOf={(n) => decisionHref(ctx, d, ref.decision_tick, n)} />
      </div>
    </div>
  );
}

/** Death summary tile: win probability lost through avoidable deaths (mistake, blunder), and the label counts. */
export function AvoidableTile({ summary }: { summary: Summary }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const v = summary.wp_lost_avoidable;
  const labels = Object.entries(summary.labels)
    .map(([l, n]) => t("references.labelCount", { label: translated(t, `gameReview.label.${l}`, l), n: fmt.number(n) }))
    .join(" · ");
  return (
    <StatTile
      icon={ShieldAlert}
      label={t("references.avoidable")}
      value={v == null ? fmt.number(null) : t("deathCost.rounds", { n: fmt.number(v, 1) })}
      sub={
        <>
          {t("references.avoidableSub", { n: fmt.number(summary.deaths_avoidable) })}
          {labels && <span className={s.labels}>{labels}</span>}
        </>
      }
    />
  );
}
