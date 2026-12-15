import type { TFunction } from "i18next";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import type { Schemas } from "../api/client";
import { deathNote, translated } from "../i18n/deathNote";
import { useFormat } from "../i18n/useFormat";
import { CopyGoto } from "./CopyGoto";
import { type Player, killerText, replayHref } from "./helpers";
import styles from "./match.module.css";

type Mechanics = Schemas["MechanicsRow"];
type TagRow = Schemas["TagCompare"];
type Round = Schemas["RoundRow"];
type Death = Schemas["Death"];

/** Where a link to the radar replay should point: demo, player, and ?lang= to carry over. */
export interface LinkCtx {
  demoId: string;
  player: Player;
  lang?: string | null;
}

/** Mechanics columns, in the Streamlit order, with their label key and decimals. */
const MECH_COLS = [
  { key: "engaged", label: "metric.duels.label", digits: 0 },
  { key: "xh_med_deg", label: "metric.crosshair.label", digits: 1 },
  { key: "ttd_med_ms", label: "metric.ttd.label", digits: 0 },
  { key: "tts_med_ms", label: "metric.tts.label", digits: 0 },
  { key: "pct_acc_speed", label: "metric.accuracy.label", digits: 0 },
  { key: "pct_edge", label: "metric.edge.label", digits: 0 },
  { key: "pct_duel_win", label: "metric.duelWin.label", digits: 0 },
] as const;

/** This match vs your other matches vs donk FACEIT (all maps and this map). */
export function MechanicsTable({ rows, map }: { rows: Mechanics[]; map: string }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  return (
    <div className={styles.tableWrap}>
      <table className={styles.table}>
        <thead>
          <tr>
            <th>{t("matchReview.compareCol")}</th>
            {MECH_COLS.map((c) => (
              <th key={c.key} className={styles.n}>
                {t(c.label)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.row} className={r.row === "this_match" ? styles.thisRow : undefined}>
              <td>{t(`compare.${r.row}`, { map })}</td>
              {MECH_COLS.map((c) => (
                <td key={c.key} className={styles.n}>
                  {fmt.number(r[c.key], c.digits)}
                </td>
              ))}
            </tr>
          ))}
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
    <div className={styles.tableWrap}>
      <table className={styles.table}>
        <thead>
          <tr>
            <th>{t("matchReview.col.cause")}</th>
            <th className={styles.n}>{t("matchReview.col.count")}</th>
            <th className={styles.n}>{t("matchReview.col.pctThis")}</th>
            <th className={styles.n}>{t("matchReview.col.pctUsual")}</th>
            <th className={styles.n}>{t("matchReview.col.pctDonk")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.tag}>
              <td title={translated(t, `tag.${r.tag}.desc`, "")}>{translated(t, `tag.${r.tag}.label`, r.tag)}</td>
              <td className={styles.n}>
                {fmt.number(r.n_this)}/{fmt.number(r.deaths_this)}
              </td>
              <td className={styles.n}>{fmt.number(r.pct_this)}</td>
              <td className={styles.n}>{fmt.number(r.pct_other_matches)}</td>
              <td className={styles.n}>{fmt.number(r.pct_donk_faceit)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const tagList = (t: TFunction, tags: readonly string[] | null | undefined) =>
  tags?.length ? tags.map((tag) => translated(t, `tag.${tag}.label`, tag)).join(", ") : t("matchReview.noTag");

/** One cell per round: result as colour AND letter, kills, death mark; each a link to the radar replay. */
export function RoundStrip({ rounds, ctx }: { rounds: Round[]; ctx: LinkCtx }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  return (
    <nav
      aria-label={t("matchReview.roundsTitle")}
      className={styles.strip}
      style={{ gridTemplateColumns: `repeat(${Math.max(rounds.length, 1)}, minmax(0, 1fr))` }}
    >
      {rounds.map((r) => {
        const win = r.result === "win";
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
            className={styles.round}
            to={replayHref(ctx.demoId, r.round_num, r.freeze_end_tick, ctx.player, ctx.lang)}
            title={tip}
            aria-label={tip}
          >
            <span className={styles.roundNum}>{r.round_num}</span>
            <span className={`${styles.result} ${win ? styles.win : styles.loss}`}>
              {win ? t("matchReview.winShort") : t("matchReview.lossShort")}
            </span>
            <span className={styles.kills}>{t("matchReview.killsShort", { n: fmt.number(r.kills) })}</span>
            <span className={styles.died}>{r.died ? "✕" : ""}</span>
          </Link>
        );
      })}
    </nav>
  );
}

/** Deaths ranked by priority (the API order): what killed you, the tags, the numbers, and where to rewatch. */
export function DeathList({ deaths, ctx }: { deaths: Death[]; ctx: LinkCtx }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  if (!deaths.length) return <p className={styles.caption}>{t("matchReview.noDeaths")}</p>;
  return (
    <ol className={styles.cards} style={{ listStyle: "none", padding: 0, margin: 0 }}>
      {deaths.map((d) => (
        <li key={`${d.round}-${d.goto_tick}`} className={styles.card}>
          <div>
            <p className={styles.head}>{t("matchReview.deathHead", { rank: d.rank, round: d.round, time: d.time })}</p>
            <p className={styles.sub}>{killerText(d.killer, d.killer_weapon, d.headshot)}</p>
          </div>
          <div>
            <p className={styles.tags}>{tagList(t, d.tags)}</p>
            <p>{deathNote(d.facts, d.kill_type, t, fmt)}</p>
            <CopyGoto tick={d.goto_tick} />
          </div>
          <Link
            className={styles.button}
            to={replayHref(ctx.demoId, d.round, d.goto_tick, ctx.player, ctx.lang)}
            title={t("matchReview.radarTitle")}
          >
            {t("matchReview.radar")}
          </Link>
        </li>
      ))}
    </ol>
  );
}
