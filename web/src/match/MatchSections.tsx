import type { TFunction } from "i18next";
import { Radar, Skull } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import type { Schemas } from "../api/client";
import { useLabelMutation, useLabels } from "../api/queries";
import { deathNote, translated } from "../i18n/deathNote";
import { useFormat } from "../i18n/useFormat";
import { Meter, Notice } from "../ui";
import { compare, cx, toneClass, ui } from "../ui/helpers";
import { CopyGoto } from "./CopyGoto";
import { WpDrop } from "./DeathCost";
import { DeathLabel, DeathReference } from "./DeathReview";
import { type Player, deathAnchor, killerText, labelProgress, replayHref } from "./helpers";
import styles from "./match.module.css";
import { TagLabels } from "./TagLabels";

type Mechanics = Schemas["MechanicsRow"];
type TagRow = Schemas["TagCompare"];
type Round = Schemas["RoundRow"];
type Death = Schemas["Death"];

/** Where a link to the radar replay should point: demo, player, and ?lang= to carry over. */
export interface LinkCtx {
  demoId: string;
  player: Player;
  lang?: string | null;
  /** the match's tick rate: replay links to a decision point start a few seconds before it */
  tickRate?: number;
}

/** Mechanics columns, in the Streamlit order, with their label key, decimals and which way is better. */
const MECH_COLS = [
  { key: "engaged", label: "metric.duels.label", digits: 0, lower: null },
  { key: "xh_med_deg", label: "metric.crosshair.label", digits: 1, lower: true },
  { key: "ttd_med_ms", label: "metric.ttd.label", digits: 0, lower: true },
  { key: "tts_med_ms", label: "metric.tts.label", digits: 0, lower: true },
  { key: "pct_acc_speed", label: "metric.accuracy.label", digits: 0, lower: false },
  { key: "pct_edge", label: "metric.edge.label", digits: 0, lower: true },
  { key: "pct_duel_win", label: "metric.duelWin.label", digits: 0, lower: false },
] as const;

/** A dot in the group color before a comparison row, so the rows match the charts. */
const ROW_DOT: Record<string, string> = {
  this_match: "var(--c-jkowi)",
  other_matches: "var(--c-jkowi)",
  donk_faceit: "var(--c-donk-faceit)",
  donk_faceit_map: "var(--c-donk-faceit)",
};

/** This match vs your other matches vs donk FACEIT (all maps and this map); this match is marked vs donk. */
export function MechanicsTable({ rows, map }: { rows: Mechanics[]; map: string }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const donk = rows.find((r) => r.row === "donk_faceit_map") ?? rows.find((r) => r.row === "donk_faceit");
  return (
    <div className={cx(ui.tableWrap, styles.inset)}>
      <table className={ui.table}>
        <thead>
          <tr>
            <th>{t("matchReview.compareCol")}</th>
            {MECH_COLS.map((c) => (
              <th key={c.key} className={ui.n}>
                {t(c.label)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const mine = r.row === "this_match";
            return (
              <tr key={r.row} className={mine ? ui.highlightRow : undefined}>
                <th scope="row">
                  <span className={styles.rowDot} style={{ background: ROW_DOT[r.row] ?? "var(--ink-3)", opacity: r.row === "other_matches" ? 0.5 : 1 }} />
                  {t(`compare.${r.row}`, { map })}
                </th>
                {MECH_COLS.map((c) => (
                  <td key={c.key} className={cx(ui.n, mine && c.lower != null && toneClass(compare(r[c.key], donk?.[c.key], c.lower)))}>
                    {fmt.number(r[c.key], c.digits)}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** Share of deaths per tag: this match, your other matches, donk FACEIT. */
export function DeathTagsTable({ rows }: { rows: TagRow[] }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  return (
    <div className={cx(ui.tableWrap, styles.inset)}>
      <table className={ui.table}>
        <thead>
          <tr>
            <th>{t("matchReview.col.cause")}</th>
            <th className={ui.n}>{t("matchReview.col.count")}</th>
            <th className={ui.c}>{t("matchReview.col.pctThis")}</th>
            <th className={ui.n}>{t("matchReview.col.pctUsual")}</th>
            <th className={ui.n}>{t("matchReview.col.pctDonk")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.tag}>
              <th scope="row" title={translated(t, `tag.${r.tag}.desc`, "")}>
                {translated(t, `tag.${r.tag}.label`, r.tag)}
              </th>
              <td className={ui.n}>
                {fmt.number(r.n_this)}/{fmt.number(r.deaths_this)}
              </td>
              <td className={ui.c}>
                {/* a cause of death is worse when it is more common than for donk */}
                <Meter pct={r.pct_this} tone={compare(r.pct_this, r.pct_donk_faceit, true)}>
                  {fmt.number(r.pct_this)}
                </Meter>
              </td>
              <td className={cx(ui.n, ui.muted)}>{fmt.number(r.pct_other_matches)}</td>
              <td className={ui.n}>{fmt.number(r.pct_donk_faceit)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const tagList = (t: TFunction, tags: readonly string[] | null | undefined) =>
  tags?.length ? tags.map((tag) => translated(t, `tag.${tag}.label`, tag)).join(", ") : t("matchReview.noTag");

/**
 * One cell per round: result as colour AND letter, the side as a coloured top edge, kills, death mark;
 * each a link to the radar replay. A gap marks the side switch (half time, overtime halves).
 */
export function RoundStrip({ rounds, ctx }: { rounds: Round[]; ctx: LinkCtx }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  return (
    <nav aria-label={t("matchReview.roundsTitle")} className={styles.strip}>
      {rounds.map((r, i) => {
        const win = r.result === "win";
        const switched = i > 0 && rounds[i - 1].side !== r.side;
        const tip = [
          t("matchReview.roundTip", {
            round: r.round_num,
            side: translated(t, `side.${r.side}`, r.side),
            result: translated(t, `result.${r.result}`, r.result),
            kills: fmt.number(r.kills),
            won: fmt.number(r.duels_won),
            duels: fmt.number(r.duels),
          }),
          r.died ? t("matchReview.roundTipDeath", { tags: tagList(t, r.tags) }) : null,
        ]
          .filter(Boolean)
          .join(" · ");
        return (
          <Link
            key={r.round_num}
            className={cx(styles.round, switched && styles.switched, r.side === "CT" ? styles.ct : styles.t)}
            to={replayHref(ctx.demoId, r.round_num, r.freeze_end_tick, ctx.player, ctx.lang)}
            title={tip}
            aria-label={tip}
          >
            <span className={styles.roundNum}>{r.round_num}</span>
            <span className={cx(styles.result, win ? styles.win : styles.loss)}>{win ? t("matchReview.winShort") : t("matchReview.lossShort")}</span>
            <span className={styles.kills}>{r.kills > 0 ? t("matchReview.killsShort", { n: fmt.number(r.kills) }) : " "}</span>
            <span className={styles.died}>{r.died ? <Skull size={13} aria-hidden /> : null}</span>
          </Link>
        );
      })}
    </nav>
  );
}

/** Deaths, costliest first (the API order, by win probability lost): what killed you, what it cost, its G3 label, the tags,
 * the numbers, what pros usually did in similar spots (G9b, with ghost examples), and where to rewatch. */
export function DeathList({ deaths, ctx, refsLoading = false }: { deaths: Death[]; ctx: LinkCtx; refsLoading?: boolean }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const labels = useLabels(ctx.demoId, ctx.player);
  const setLabel = useLabelMutation(ctx.demoId, ctx.player);
  if (!deaths.length) return <p className={ui.muted}>{t("matchReview.noDeaths")}</p>;
  const progress = labelProgress(deaths, labels.data);
  return (
    <>
      <ol className={styles.cards}>
        {deaths.map((d) => (
          <li key={`${d.round}-${d.goto_tick}`} id={deathAnchor(d.cost_rank)} className={styles.card}>
            <span className={styles.rank}>{d.cost_rank}</span>
            <div className={styles.cardBody}>
              <div className={styles.cardTop}>
                <p className={styles.head}>{t("matchReview.deathHead", { rank: d.cost_rank, round: d.round, time: d.time })}</p>
                <p className={styles.sub}>
                  <Skull size={13} aria-hidden /> {killerText(d.killer, d.killer_weapon, d.headshot)}
                </p>
                <WpDrop d={d} />
                {d.label && <DeathLabel label={d.label} />}
              </div>
              <div className={ui.chips} aria-label={tagList(t, d.tags)}>
                <TagLabels death={d} labels={labels.data} onSet={(l) => setLabel.mutate([l])} />
              </div>
              <p className={styles.note}>{deathNote(d.facts, d.kill_type, t, fmt)}</p>
              <DeathReference d={d} ctx={ctx} loading={refsLoading} />
            </div>
            <div className={styles.cardActions}>
              <Link className={ui.button} to={replayHref(ctx.demoId, d.round, d.goto_tick, ctx.player, ctx.lang)} title={t("matchReview.radarTitle")}>
                <Radar size={15} aria-hidden />
                {t("matchReview.radar")}
              </Link>
              <CopyGoto tick={d.goto_tick} />
            </div>
          </li>
        ))}
      </ol>
      {setLabel.error && (
        <Notice tone="error" role="alert" className={styles.labelError}>
          {t("labels.error", { message: setLabel.error.message })}
        </Notice>
      )}
      {progress.total > 0 && (
        <p className={ui.caption}>
          {t("labels.hint")} {t("labels.progress", { done: fmt.number(progress.done), total: fmt.number(progress.total) })}
        </p>
      )}
    </>
  );
}
