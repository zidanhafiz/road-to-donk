import { Skull, TrendingDown } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import type { Schemas } from "../api/client";
import { useFormat } from "../i18n/useFormat";
import { StatTile, Tiles } from "../ui";
import { cx, ui } from "../ui/helpers";
import { AvoidableTile } from "./DeathReview";
import { deathAnchor, wpPct } from "./helpers";
import styles from "./match.module.css";

type Death = Schemas["Death"];
type Summary = Schemas["DeathSummary"];

/** Before, after and the points lost, all from the rounded values so the three always agree. */
function rounded(before: number, after: number) {
  const b = wpPct(before) ?? 0;
  const a = wpPct(after) ?? 0;
  return { b, a, lost: b - a };
}

/**
 * What one death cost: the team's win probability before → after as a small bar (the lost part red)
 * plus the numbers, rounded to 5%. The numbers carry the meaning; the tooltip names the evidence (n).
 */
export function WpDrop({ d }: { d: Death }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  if (d.wp_before == null || d.wp_after == null) {
    return <span className={cx(styles.wp, ui.muted)}>{t("deathCost.none")}</span>;
  }
  const { b, a, lost } = rounded(d.wp_before, d.wp_after);
  const vals = { before: fmt.percent(b), after: fmt.percent(a) };
  const tip = d.wp_n == null ? t("deathCost.tipLast", vals) : t("deathCost.tip", { ...vals, n: fmt.number(d.wp_n) });
  return (
    <span className={styles.wp} title={tip} aria-label={tip} role="img">
      <span className={styles.wpBar} aria-hidden>
        <span className={styles.wpKept} style={{ width: `${Math.min(a, b)}%` }} />
        {lost > 0 && <span className={styles.wpLost} style={{ left: `${a}%`, width: `${lost}%` }} />}
      </span>
      <span className={styles.wpText} aria-hidden>
        {t("deathCost.beforeAfter", vals)}
      </span>
      <b className={cx(styles.wpDelta, lost > 0 && ui.bad)} aria-hidden>
        {lost > 0 ? `−${fmt.number(lost)}` : lost < 0 ? `+${fmt.number(-lost)}` : "±0"}
      </b>
    </span>
  );
}

/** Match summary of the deaths: total win probability lost, the part lost through avoidable deaths (G9b), then the
 * costliest deaths, each linking to its card (`cardHref`: the card's address, e.g. on another tab of the page;
 * by default an anchor on this page). */
export function DeathSummaryTiles({
  summary,
  deaths,
  cardHref = (rank) => `#${deathAnchor(rank)}`,
}: {
  summary: Summary;
  deaths: Death[];
  cardHref?: (costRank: number) => string;
}) {
  const { t } = useTranslation();
  const fmt = useFormat();
  if (!deaths.length) return null;
  const total = summary.wp_lost_total;
  return (
    <div className={styles.costTiles}>
      <Tiles>
        <StatTile
          icon={TrendingDown}
          label={t("deathCost.total")}
          value={total == null ? fmt.number(null) : t("deathCost.rounds", { n: fmt.number(total, 1) })}
          sub={total == null ? t("deathCost.totalNone") : t("deathCost.totalSub", { n: fmt.number(summary.deaths_with_wp) })}
        />
        {Object.keys(summary.labels).length > 0 && <AvoidableTile summary={summary} />}
        {summary.costliest.map((c) => {
          const { b, a, lost } = rounded(c.wp_before, c.wp_after);
          return (
            <StatTile
              key={c.cost_rank}
              icon={Skull}
              label={
                <Link className={styles.tileLink} to={cardHref(c.cost_rank)}>
                  {t("matchReview.deathHead", { rank: c.cost_rank, round: c.round, time: c.time })}
                </Link>
              }
              value={lost > 0 ? `−${fmt.percent(lost)}` : fmt.percent(lost)}
              sub={t("deathCost.beforeAfter", { before: fmt.percent(b), after: fmt.percent(a) })}
              tone={lost > 0 ? "worse" : undefined}
            />
          );
        })}
      </Tiles>
      <p className={ui.caption}>{t("deathCost.caption")}</p>
    </div>
  );
}
