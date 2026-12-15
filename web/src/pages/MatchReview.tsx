import { useEffect } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import type { Schemas } from "../api/client";
import { useMatch, useMatches } from "../api/queries";
import { translated } from "../i18n/deathNote";
import { useFormat } from "../i18n/useFormat";
import { CoachSection } from "../match/CoachSection";
import { DEFAULT_PLAYER, isPlayer, matchHref } from "../match/helpers";
import { DeathList, DeathTagsTable, type LinkCtx, MechanicsTable, RoundStrip } from "../match/MatchSections";
import styles from "./MatchReview.module.css";

type Detail = Schemas["MatchDetail"];

function Kpi({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className={styles.kpi}>
      <div className={styles.kpiLabel}>{label}</div>
      <div className={styles.kpiValue}>{value}</div>
      {sub && <div className={styles.kpiSub}>{sub}</div>}
    </div>
  );
}

function Review({ d, ctx }: { d: Detail; ctx: LinkCtx }) {
  const { t, i18n } = useTranslation();
  const fmt = useFormat();
  const m = d.match;
  const resultClass = { win: styles.win, loss: styles.loss, draw: styles.draw }[m.result];
  return (
    <>
      <div className={styles.kpis}>
        <div className={styles.kpi}>
          <div className={styles.kpiLabel}>{t("matchReview.kpi.score")}</div>
          <div className={styles.kpiValue}>
            {m.rounds_won}-{m.rounds_lost}
          </div>
          <div className={`${styles.kpiSub} ${resultClass}`}>
            {translated(t, `result.${m.result}`, m.result)} · {m.map}
          </div>
        </div>
        <Kpi label={t("matchReview.kpi.kd")} value={`${fmt.number(m.kills)}/${fmt.number(m.deaths)}`} />
        <Kpi label={t("matchReview.kpi.duelWin")} value={fmt.percent(m.duel_win_pct)} />
        <Kpi label={t("matchReview.kpi.ttd")} value={fmt.ms(m.ttd_ms)} />
      </div>
      {m.faceit_url && (
        <p className={styles.faceit}>
          <a href={m.faceit_url} target="_blank" rel="noreferrer noopener">
            {t("matchReview.faceitRoom")} ↗
          </a>
        </p>
      )}

      <h2>{t("coach.title")}</h2>
      {/* keyed: a pending/failed paid request belongs to one match and one language */}
      <CoachSection key={`${ctx.demoId}|${ctx.player}|${i18n.language}`} deaths={d.deaths} ctx={ctx} />

      <h2>{t("matchReview.mechanicsTitle")}</h2>
      <MechanicsTable rows={d.mechanics} map={m.map} />
      <p className={styles.caption}>{t("matchReview.mechanicsCaption")}</p>

      <h2>{t("matchReview.roundsTitle")}</h2>
      <RoundStrip rounds={d.rounds} ctx={ctx} />
      <p className={styles.caption}>{t("matchReview.roundsHint")}</p>

      <h2>{t("matchReview.causesTitle")}</h2>
      <DeathTagsTable rows={d.death_tags} />

      <h2>{t("matchReview.deathsTitle")}</h2>
      <p className={styles.caption} style={{ marginBottom: 8 }}>
        {t("matchReview.deathsCaptionBefore")} <code>{`playdemo ${d.playdemo}`}</code>
        {t("matchReview.deathsCaptionAfter")}
      </p>
      <DeathList deaths={d.deaths} ctx={ctx} />
    </>
  );
}

/**
 * Match review: KPIs, AI coach, mechanics vs your usual and donk, rounds, causes of death and the
 * deaths worth rewatching. The URL names the match (/match/<demo>?player=), like the radar replay.
 */
export function MatchReview() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const params = useParams();
  const [search] = useSearchParams();

  const fromUrl = search.get("player");
  const player = isPlayer(fromUrl) ? fromUrl : DEFAULT_PLAYER;
  const lang = search.get("lang");
  const matches = useMatches(player);
  const demoId = params.demoId ?? matches.data?.matches[0]?.demo_id;
  const detail = useMatch(demoId, player);

  // Name the newest match in the URL once it is known, so the address can be shared as is
  useEffect(() => {
    if (params.demoId || !demoId) return;
    navigate({ pathname: `/match/${encodeURIComponent(demoId)}`, search: search.toString() ? `?${search}` : "" }, { replace: true });
  }, [params.demoId, demoId, search, navigate]);

  const error = matches.error ?? detail.error;
  const ctx: LinkCtx | undefined = demoId ? { demoId, player, lang } : undefined;

  return (
    <section className={styles.page}>
      <h1>{t("matchReview.title")}</h1>
      <div className={styles.pickers}>
        <label className={styles.field}>
          {t("matchReview.match")}
          <select value={demoId ?? ""} onChange={(e) => navigate(matchHref(e.target.value, player, lang))}>
            {(matches.data?.matches ?? []).map((m) => (
              <option key={m.demo_id} value={m.demo_id}>
                {t("replay.matchOption", {
                  no: m.match_no,
                  map: m.map,
                  score: `${m.rounds_won}-${m.rounds_lost}`,
                  source: m.source,
                  demo: m.demo_id,
                })}
              </option>
            ))}
          </select>
        </label>
      </div>

      {error ? (
        <p role="alert">{t("common.error", { message: error.message })}</p>
      ) : matches.data && !matches.data.matches.length ? (
        <p>
          <Link to="/ingest">{t("common.noData")}</Link>
        </p>
      ) : detail.data && ctx ? (
        <Review d={detail.data} ctx={ctx} />
      ) : (
        <p>{t("common.loading")}</p>
      )}
    </section>
  );
}
