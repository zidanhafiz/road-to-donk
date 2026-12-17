import { useTranslation } from "react-i18next";
import { useParams, useSearchParams } from "react-router";
import type { Schemas } from "../../api/client";
import { useMatch } from "../../api/queries";
import { translated } from "../../i18n/deathNote";
import { useFormat } from "../../i18n/useFormat";
import {
  CARD_COLUMNS,
  CARD_METRICS,
  type CardColumn,
  type Verdict,
  kdRatio,
  mapName,
  mechanicsByColumn,
  topDeathCauses,
  verdict,
} from "../../obs/matchCard";
import { ObsMessage, ObsStage } from "../../obs/ObsStage";
import { isTransparent, parsePlayer } from "../../obs/params";
import styles from "./ObsMatchCard.module.css";

type Detail = Schemas["MatchDetail"];

const ARROW: Record<Verdict, string> = { better: "▲", worse: "▼", same: "=" };

/** The comparison column headers: colour and a text label (colour is never the only signal). */
function ColumnHead({ col, tone, map }: { col: CardColumn; tone: string; map: string }) {
  const { t } = useTranslation();
  const label =
    col === "other_matches"
      ? t("obs.card.usual")
      : col === "donk_faceit_map"
        ? t("obs.card.donkMap", { map: mapName(map) })
        : t(`compare.${col}`);
  return <span className={col === "this_match" ? tone : col === "donk_faceit_map" ? styles.donk_faceit : styles[col]}>{label}</span>;
}

/** The player's group colour, as in the charts: jkowi blue, donk FACEIT orange, donk tournament green. */
function toneOf(m: Detail["match"]): string {
  if (m.player !== "donk") return styles.toneJkowi;
  return m.source === "pro" ? styles.toneDonkPro : styles.toneDonkFaceit;
}

/** The 1920x1080 card of one match. Only text from the API, rendered as JSX text. */
export function MatchCard({ detail }: { detail: Detail }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const m = detail.match;
  const by = mechanicsByColumn(detail.mechanics);
  // "donk on this map" only when donk has FACEIT duels on it
  const cols = CARD_COLUMNS.filter((c) => c !== "donk_faceit_map" || by[c]);
  const causes = topDeathCauses(detail.death_tags);
  const kd = kdRatio(m.kills, m.deaths);
  const result = m.result as "win" | "loss" | "draw";
  const tone = toneOf(m);

  return (
    <div className={styles.card}>
      <header className={styles.head}>
        <div>
          <div className={styles.title}>
            <span className={tone}>{m.player}</span>
            <span className={styles.sep}>·</span>
            {mapName(m.map)}
          </div>
          <div className={styles.meta}>
            {t("obs.card.match", { no: m.match_no })} · {fmt.date(m.played_at)}
            {!m.date_known && ` (${t("obs.card.estimated")})`}
          </div>
        </div>
        <div className={`${styles.result} ${styles[result]}`}>
          <span className={styles.resultWord}>{t(`result.${result}`)}</span>
          <span className={styles.score}>{`${m.rounds_won}–${m.rounds_lost}`}</span>
        </div>
      </header>

      <div className={styles.body}>
        <section className={styles.panel}>
          <h2 className={styles.h2}>{t("obs.card.mechanics")}</h2>
          <table className={styles.table}>
            <thead>
              <tr>
                <th />
                {cols.map((c) => (
                  <th key={c} className={styles.num}>
                    <ColumnHead col={c} tone={tone} map={m.map} />
                    <div className={styles.duels}>{t("obs.card.duels", { n: fmt.number(by[c]?.engaged) })}</div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {CARD_METRICS.map((mt) => {
                const v = (c: CardColumn) => by[c]?.[mt.field];
                const vd = verdict(v("this_match"), v("other_matches"), mt);
                return (
                  <tr key={mt.key}>
                    <th scope="row" className={styles.metric}>
                      {t(`metric.${mt.key}.label`)}
                      <div className={styles.hint}>{t(`metric.${mt.key}.hint`)}</div>
                    </th>
                    {cols.map((c) => (
                      <td key={c} className={`${styles.num} ${c === "this_match" ? styles.thisValue : ""}`}>
                        {fmt.number(v(c), mt.digits)}
                        {/* this match against the usual: arrow and word, not colour alone */}
                        {c === "this_match" && vd && <div className={`${styles.verdict} ${styles[vd]}`}>{`${ARROW[vd]} ${t(`obs.card.${vd}`)}`}</div>}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className={styles.note}>{t("obs.card.note")}</p>
        </section>

        <aside className={styles.side}>
          <section className={styles.panel}>
            <h2 className={styles.h2}>{t("obs.card.kd")}</h2>
            <div className={styles.kd}>{fmt.number(kd, 2)}</div>
            <div className={styles.kdSub}>{t("obs.card.kills", { kills: fmt.number(m.kills), deaths: fmt.number(m.deaths) })}</div>
          </section>
          <section className={`${styles.panel} ${styles.grow}`}>
            <h2 className={styles.h2}>{t("obs.card.deaths")}</h2>
            {causes.length ? (
              <ol className={styles.causes}>
                {causes.map((c) => (
                  <li key={c.tag}>
                    <div className={styles.causeName}>{translated(t, `tag.${c.tag}.label`, c.tag)}</div>
                    <div className={styles.causeCount}>
                      {t("obs.card.deathCount", { n: fmt.number(c.n_this), deaths: fmt.number(c.deaths_this) })}
                    </div>
                    <div className={styles.causeCompare}>
                      {t("obs.card.deathCompare", {
                        pct: fmt.percent(c.pct_this),
                        usual: fmt.percent(c.pct_other_matches),
                        donk: fmt.percent(c.pct_donk_faceit),
                      })}
                    </div>
                  </li>
                ))}
              </ol>
            ) : (
              <p className={styles.causeCompare}>{t("obs.card.noDeaths")}</p>
            )}
          </section>
        </aside>
      </div>
    </div>
  );
}

/** /obs/match-card/:demoId — one match as a 1920x1080 card (?player=, ?transparent=1, ?lang=). */
export function ObsMatchCard() {
  const { t } = useTranslation();
  const { demoId } = useParams();
  const [search] = useSearchParams();
  const q = useMatch(demoId, parsePlayer(search));
  return (
    <ObsStage className={isTransparent(search) ? styles.clear : undefined}>
      {q.isError ? (
        <ObsMessage role="alert">{t("common.error", { message: q.error.message })}</ObsMessage>
      ) : q.data ? (
        <MatchCard detail={q.data} />
      ) : (
        <ObsMessage role="status">{t("common.loading")}</ObsMessage>
      )}
    </ObsStage>
  );
}
