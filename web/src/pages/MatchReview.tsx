import { BrainCircuit, Crosshair, ExternalLink, Gauge, ListOrdered, ScanEye, Skull, Sparkles, Swords, Timer } from "lucide-react";
import { useEffect, useMemo } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate, useParams, useSearchParams } from "react-router";
import type { Schemas } from "../api/client";
import { useMatch, useMatches, useReferences } from "../api/queries";
import { translated } from "../i18n/deathNote";
import { useFormat } from "../i18n/useFormat";
import { CoachSection } from "../match/CoachSection";
import { DeathSummaryTiles } from "../match/DeathCost";
import { DEFAULT_PLAYER, isPlayer, matchHref, referencesPending, withReferences } from "../match/helpers";
import { DeathList, DeathTagsTable, type LinkCtx, MechanicsTable, RoundStrip } from "../match/MatchSections";
import { AiGameReview } from "../review/AiGameReview";
import { Card, EmptyState, ErrorNotice, Loading, MapBadge, Notice, SelectField, StatTile, Tiles } from "../ui";
import { compare, cx, mapArt, ui } from "../ui/helpers";
import styles from "./MatchReview.module.css";

type Detail = Schemas["MatchDetail"];
type Match = Schemas["MatchRow"];

const SECTIONS = [
  { id: "coach", key: "coach.title", icon: Sparkles },
  { id: "ai", key: "aiReview.title", icon: BrainCircuit },
  { id: "mechanics", key: "matchReview.nav.mechanics", icon: Crosshair },
  { id: "rounds", key: "matchReview.roundsTitle", icon: ListOrdered },
  { id: "causes", key: "matchReview.causesTitle", icon: ScanEye },
  { id: "deaths", key: "matchReview.nav.deaths", icon: Skull },
] as const;

/** Result, score, map and date over the map's radar art (blurred, decorative). */
function Hero({ m, picker }: { m: Match; picker: React.ReactNode }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const tone = m.result === "win" ? ui.good : m.result === "loss" ? ui.bad : undefined;
  return (
    <header className={styles.hero}>
      <div className={styles.heroArt} style={{ backgroundImage: `url("${mapArt(m.map)}")` }} aria-hidden />
      <div className={styles.heroBody}>
        <div className={styles.heroMain}>
          <div className={styles.scoreBox}>
            <span className={cx(styles.resultWord, tone)}>{translated(t, `result.${m.result}`, m.result)}</span>
            <span className={styles.score}>
              {m.rounds_won}:{m.rounds_lost}
            </span>
          </div>
          <div className={styles.heroMeta}>
            <span className={styles.metaChip}>
              <MapBadge map={m.map} />
            </span>
            <span className={styles.metaText}>
              {t("matchReview.matchNo", { no: m.match_no })} · {m.date_known ? "" : "~"}
              {fmt.date(m.date)} · {m.source}
            </span>
            {m.faceit_url && (
              <a className={ui.button} href={m.faceit_url} target="_blank" rel="noreferrer noopener">
                {t("matchReview.faceitRoom")}
                <ExternalLink size={14} aria-hidden />
              </a>
            )}
          </div>
        </div>
        <div className={styles.heroPicker}>{picker}</div>
      </div>
      <nav className={styles.sections} aria-label={t("matchReview.nav.label")}>
        {SECTIONS.map((s) => (
          <a key={s.id} href={`#${s.id}`} className={styles.sectionLink}>
            <s.icon size={15} aria-hidden />
            {t(s.key)}
          </a>
        ))}
      </nav>
    </header>
  );
}

function Review({ d, ctx }: { d: Detail; ctx: LinkCtx }) {
  const { t, i18n } = useTranslation();
  const fmt = useFormat();
  const m = d.match;
  // The match detail reads references from a fresh cache only (fast); when they are missing or stale,
  // fetch them here (the API builds them, seconds) and fill the death cards when they arrive.
  const pending = referencesPending(d.references_state);
  const refs = useReferences(pending ? ctx.demoId : undefined, ctx.player);
  const deaths = useMemo(() => withReferences(d.deaths, pending ? refs.data?.cases : undefined), [d.deaths, pending, refs.data]);
  const refsError = d.references_error ?? (pending && refs.error ? refs.error.message : null);
  const me = d.mechanics.find((r) => r.row === "this_match");
  // donk on this map when the data has it, else donk on all maps
  const donk = d.mechanics.find((r) => r.row === "donk_faceit_map") ?? d.mechanics.find((r) => r.row === "donk_faceit");
  const donkName = donk ? t(`compare.${donk.row}`, { map: m.map }) : "";
  const vs = (v: number | null | undefined, text: (v: number) => string) => (donk && v != null ? t("matchReview.vsRef", { who: donkName, value: text(v) }) : undefined);
  return (
    <>
      <Tiles>
        <StatTile icon={Swords} label={t("matchReview.kpi.kd")} value={`${fmt.number(m.kills)}/${fmt.number(m.deaths)}`} sub={t("matchReview.duelsCount", { n: fmt.number(m.engaged) })} />
        <StatTile
          icon={Gauge}
          label={t("matchReview.kpi.duelWin")}
          value={fmt.percent(m.duel_win_pct)}
          sub={vs(donk?.pct_duel_win, fmt.percent)}
          tone={compare(m.duel_win_pct, donk?.pct_duel_win, false)}
        />
        <StatTile icon={Timer} label={t("matchReview.kpi.ttd")} value={fmt.ms(m.ttd_ms)} sub={vs(donk?.ttd_med_ms, fmt.ms)} tone={compare(m.ttd_ms, donk?.ttd_med_ms, true)} />
        <StatTile
          icon={Crosshair}
          label={t("matchReview.kpi.crosshair")}
          value={`${fmt.number(me?.xh_med_deg, 1)}°`}
          sub={vs(donk?.xh_med_deg, (v) => `${fmt.number(v, 1)}°`)}
          tone={compare(me?.xh_med_deg, donk?.xh_med_deg, true)}
        />
      </Tiles>

      <Card id="coach" title={t("coach.title")} icon={Sparkles} className={styles.anchor}>
        {/* keyed: a pending/failed paid request belongs to one match and one language */}
        <CoachSection key={`${ctx.demoId}|${ctx.player}|${i18n.language}`} deaths={deaths} ctx={ctx} />
      </Card>

      <Card id="ai" title={t("aiReview.title")} icon={BrainCircuit} className={styles.anchor}>
        <AiGameReview demoId={ctx.demoId} player={ctx.player} rounds={d.rounds.map((r) => r.round_num)} />
      </Card>

      <Card id="mechanics" title={t("matchReview.mechanicsTitle")} icon={Crosshair} className={styles.anchor}>
        <MechanicsTable rows={d.mechanics} map={m.map} />
        <p className={ui.caption}>{t("matchReview.mechanicsCaption")}</p>
      </Card>

      <Card id="rounds" title={t("matchReview.roundsTitle")} icon={ListOrdered} className={styles.anchor}>
        <RoundStrip rounds={d.rounds} ctx={ctx} />
        <p className={ui.caption}>{t("matchReview.roundsHint")}</p>
      </Card>

      <Card id="causes" title={t("matchReview.causesTitle")} icon={ScanEye} className={styles.anchor}>
        <DeathTagsTable rows={d.death_tags} />
      </Card>

      <Card
        id="deaths"
        title={t("matchReview.deathsTitle")}
        icon={Skull}
        className={styles.anchor}
        hint={
          <>
            {t("matchReview.deathsCaptionBefore")} <code>{`playdemo ${d.playdemo}`}</code>
            {t("matchReview.deathsCaptionAfter")}
          </>
        }
      >
        <DeathSummaryTiles summary={d.death_summary} deaths={deaths} />
        {refsError && (
          <Notice tone="warning">
            <p>{t("references.matchError", { message: refsError })}</p>
          </Notice>
        )}
        <DeathList deaths={deaths} ctx={ctx} refsLoading={pending && refs.isPending} />
      </Card>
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
  const ctx: LinkCtx | undefined = demoId ? { demoId, player, lang, tickRate: detail.data?.tick_rate } : undefined;

  const picker = (
    <SelectField label={t("matchReview.match")} value={demoId ?? ""} onChange={(v) => navigate(matchHref(v, player, lang))} width={340}>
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
    </SelectField>
  );

  return (
    <div className={ui.page}>
      <h1 className={styles.srOnly}>{t("matchReview.title")}</h1>
      {error ? (
        <ErrorNotice message={error.message} />
      ) : matches.data && !matches.data.matches.length ? (
        <Card>
          <EmptyState />
        </Card>
      ) : detail.data && ctx ? (
        <>
          <Hero m={detail.data.match} picker={picker} />
          <Review d={detail.data} ctx={ctx} />
        </>
      ) : (
        <Card>
          <Loading rows={5} />
        </Card>
      )}
    </div>
  );
}
