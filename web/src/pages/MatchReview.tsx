import { BrainCircuit, Crosshair, ExternalLink, Gauge, LayoutDashboard, ListOrdered, ScanEye, Skull, Sparkles, Swords, Timer, TrendingDown } from "lucide-react";
import { useEffect, useMemo } from "react";
import { useTranslation } from "react-i18next";
import { useLocation, useNavigate, useParams, useSearchParams } from "react-router";
import type { Schemas } from "../api/client";
import { useMatch, useMatches, useReferences } from "../api/queries";
import { translated } from "../i18n/deathNote";
import { useFormat } from "../i18n/useFormat";
import { CoachSection } from "../match/CoachSection";
import { DeathSummaryTiles } from "../match/DeathCost";
import { DEFAULT_PLAYER, deathAnchor, isPlayer, matchHref, referencesPending, withReferences } from "../match/helpers";
import { DeathList, DeathTagsTable, type LinkCtx, MechanicsTable, RoundStrip } from "../match/MatchSections";
import { type MatchTab, matchTab, tabSearch } from "../match/tabs";
import { AiGameReview } from "../review/AiGameReview";
import { Card, EmptyState, ErrorNotice, Loading, MapBadge, Notice, SelectField, StatTile, Tabs, Tiles } from "../ui";
import { compare, cx, mapArt, ui } from "../ui/helpers";
import styles from "./MatchReview.module.css";

type Detail = Schemas["MatchDetail"];
type Match = Schemas["MatchRow"];

const TABS = [
  { id: "overview", key: "matchReview.tabs.overview", icon: LayoutDashboard },
  { id: "ai", key: "matchReview.tabs.ai", icon: BrainCircuit },
  { id: "mechanics", key: "matchReview.tabs.mechanics", icon: Crosshair },
  { id: "deaths", key: "matchReview.tabs.deaths", icon: Skull },
] as const satisfies readonly { id: MatchTab; key: string; icon: unknown }[];

/** A link to another match that opens on the same tab (and Mechanics view). */
function keepTab(href: string, search: URLSearchParams): string {
  const url = new URL(href, "http://x");
  for (const k of ["tab", "view"]) {
    const v = search.get(k);
    if (v) url.searchParams.set(k, v);
  }
  return url.pathname + url.search;
}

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
    </header>
  );
}

/** Overview: the numbers at a glance, what the deaths cost (each tile opens its card on the Deaths tab), the rounds. */
function Overview({ d, ctx, deaths }: { d: Detail; ctx: LinkCtx; deaths: Schemas["Death"][] }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const [search] = useSearchParams();
  const m = d.match;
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

      {deaths.length > 0 && (
        <Card title={t("matchReview.costTitle")} icon={TrendingDown}>
          <DeathSummaryTiles summary={d.death_summary} deaths={deaths} cardHref={(rank) => `${tabSearch(search, "deaths")}#${deathAnchor(rank)}`} />
        </Card>
      )}

      <Card title={t("matchReview.roundsTitle")} icon={ListOrdered}>
        <RoundStrip rounds={d.rounds} ctx={ctx} />
        <p className={ui.caption}>{t("matchReview.roundsHint")}</p>
      </Card>
    </>
  );
}

/** Deaths: causes vs your usual and donk, then each death, costliest first, with its pro reference. */
function Deaths({ d, ctx, deaths, refsLoading, refsError }: { d: Detail; ctx: LinkCtx; deaths: Schemas["Death"][]; refsLoading: boolean; refsError: string | null }) {
  const { t } = useTranslation();
  const { hash } = useLocation();
  // a death tile on the Overview links here with #death-N: bring that card into view once it is rendered
  useEffect(() => {
    if (hash) document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView({ block: "start" });
  }, [hash]);
  return (
    <>
      <Card title={t("matchReview.causesTitle")} icon={ScanEye}>
        <DeathTagsTable rows={d.death_tags} />
      </Card>
      <Card
        title={t("matchReview.deathsTitle")}
        icon={Skull}
        hint={
          <>
            {t("matchReview.deathsCaptionBefore")} <code>{`playdemo ${d.playdemo}`}</code>
            {t("matchReview.deathsCaptionAfter")}
          </>
        }
      >
        {refsError && (
          <Notice tone="warning">
            <p>{t("references.matchError", { message: refsError })}</p>
          </Notice>
        )}
        <DeathList deaths={deaths} ctx={ctx} refsLoading={refsLoading} />
      </Card>
    </>
  );
}

function Review({ d, ctx }: { d: Detail; ctx: LinkCtx }) {
  const { t, i18n } = useTranslation();
  const [search, setSearch] = useSearchParams();
  const tab = matchTab(search);
  const m = d.match;
  // The match detail reads references from a fresh cache only (fast); when they are missing or stale, the
  // Deaths tab fetches them (the API builds them, seconds) and fills the death cards when they arrive.
  const pending = referencesPending(d.references_state);
  const refs = useReferences(pending && tab === "deaths" ? ctx.demoId : undefined, ctx.player);
  const deaths = useMemo(() => withReferences(d.deaths, pending ? refs.data?.cases : undefined), [d.deaths, pending, refs.data]);
  const refsError = d.references_error ?? (pending && refs.error ? refs.error.message : null);
  const select = (v: MatchTab) => setSearch(new URLSearchParams(tabSearch(search, v)), { replace: true });

  let panel: React.ReactNode;
  if (tab === "overview") panel = <Overview d={d} ctx={ctx} deaths={deaths} />;
  else if (tab === "ai")
    panel = (
      <>
        <Card title={t("coach.title")} icon={Sparkles}>
          {/* keyed: a pending/failed paid request belongs to one match and one language */}
          <CoachSection key={`${ctx.demoId}|${ctx.player}|${i18n.language}`} deaths={deaths} ctx={ctx} />
        </Card>
        <Card title={t("aiReview.title")} icon={BrainCircuit}>
          <AiGameReview demoId={ctx.demoId} player={ctx.player} rounds={d.rounds.map((r) => r.round_num)} />
        </Card>
      </>
    );
  else if (tab === "mechanics")
    panel = (
      <Card title={t("matchReview.mechanicsTitle")} icon={Crosshair}>
        <MechanicsTable rows={d.mechanics} map={m.map} />
        <p className={ui.caption}>{t("matchReview.mechanicsCaption")}</p>
      </Card>
    );
  else panel = <Deaths d={d} ctx={ctx} deaths={deaths} refsLoading={pending && refs.isPending} refsError={refsError} />;

  return (
    <Tabs label={t("matchReview.tabs.label")} value={tab} onChange={select} tabs={TABS.map((x) => ({ id: x.id, text: t(x.key), icon: x.icon }))}>
      {panel}
    </Tabs>
  );
}

/**
 * Match review in tabs: Overview (KPIs, what the deaths cost, rounds), AI review, Mechanics vs your usual and donk,
 * Deaths (causes and the deaths worth rewatching). The URL names the match and the tab
 * (/match/<demo>?player=&tab=), like the radar replay.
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
    <SelectField label={t("matchReview.match")} value={demoId ?? ""} onChange={(v) => navigate(keepTab(matchHref(v, player, lang), search))} width={340}>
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
