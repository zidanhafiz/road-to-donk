import { ArrowDown, ArrowUp, ArrowUpDown, Crosshair, Swords, Timer, Trophy } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useSearchParams } from "react-router";
import type { Schemas } from "../api/client";
import { useFaceit, useMatches, useProgress } from "../api/queries";
import { translated } from "../i18n/deathNote";
import type { Format } from "../i18n/format";
import { useFormat } from "../i18n/useFormat";
import { DateCell } from "../matches/DateCell";
import { FilterBar } from "../matches/FilterBar";
import { DEFAULT_SORT, type Sort, type SortKey, filterRows, firstDir, hasFilters, listFromParams, pageOf, sortRows, withParams, withoutFilters } from "../matches/list";
import { Pager } from "../matches/Pager";
import { Card, EmptyState, ErrorNotice, Loading, MapBadge, Meter, Notice, PageHeader, ResultBadge, StatTile, Tiles } from "../ui";
import { compare, cx, toneClass, ui } from "../ui/helpers";
import styles from "./Matches.module.css";

type Row = Schemas["MatchRow"];
type Recent = Schemas["RecentForm"];
type Donk = Schemas["DonkReference"];

/** "+12" / "-8": the sign is always shown, so the comparison reads at a glance. */
const signed = (fmt: Format, v: number) => (v > 0 ? "+" : "") + fmt.number(v);

/** `rows` = the matches the filters keep (the record follows them); `total` = every match. */
function Kpis({ rows, total, recent }: { rows: Row[]; total: number; recent: Recent | null | undefined }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const faceit = useFaceit();
  const elo = faceit.data?.elo ?? [];
  const last = elo.at(-1);
  const prev = elo.at(-2);

  const ttdDelta = recent?.ttd_ms != null && recent.donk_ttd_ms != null ? recent.ttd_ms - recent.donk_ttd_ms : null;
  const accDelta = recent?.acc_pct != null && recent.donk_acc_pct != null ? recent.acc_pct - recent.donk_acc_pct : null;
  const n = recent?.matches ?? 0;
  const wins = rows.filter((r) => r.result === "win").length;
  const losses = rows.filter((r) => r.result === "loss").length;

  return (
    <Tiles>
      <StatTile
        icon={Swords}
        label={t("matches.analysed")}
        value={rows.length === total ? fmt.number(total) : t("matches.filter.shown", { shown: fmt.number(rows.length), total: fmt.number(total) })}
        sub={t("matches.record", { wins: fmt.number(wins), losses: fmt.number(losses) })}
      />
      <StatTile
        icon={Trophy}
        label={t("matches.elo")}
        value={fmt.number(last?.elo)}
        sub={
          last
            ? `${last.elo != null && prev?.elo != null ? `${signed(fmt, last.elo - prev.elo)} · ` : ""}${t("matches.eloHint", {
                date: fmt.date(last.at),
                level: last.level ?? t("common.none"),
              })}`
            : faceit.isPending
              ? undefined
              : t("matches.eloMissing")
        }
      />
      <StatTile
        icon={Timer}
        label={t("matches.ttdRecent", { n })}
        value={fmt.ms(recent?.ttd_ms)}
        sub={ttdDelta != null ? t("matches.vsDonkMs", { delta: signed(fmt, ttdDelta) }) : undefined}
        tone={ttdDelta == null || ttdDelta === 0 ? undefined : ttdDelta < 0 ? "better" : "worse"} // lower is better
      />
      <StatTile
        icon={Crosshair}
        label={t("matches.accRecent", { n })}
        value={fmt.percent(recent?.acc_pct)}
        sub={accDelta != null ? t("matches.vsDonkPoints", { delta: signed(fmt, accDelta) }) : undefined}
        tone={accDelta == null || accDelta === 0 ? undefined : accDelta > 0 ? "better" : "worse"}
      />
    </Tiles>
  );
}

function MissingDemos() {
  const { t } = useTranslation();
  const fmt = useFormat();
  const missing = useFaceit().data?.missing_demos ?? [];
  if (!missing.length) return null;
  return (
    <Notice tone="warning" role="status">
      <p>{t("matches.missing", { count: missing.length })}</p>
      <ul>
        {missing.slice(0, 10).map((m) => (
          <li key={m.match_id}>
            {fmt.date(m.started_at)} ·{" "}
            {m.faceit_url ? (
              <a href={m.faceit_url} target="_blank" rel="noreferrer noopener">
                {m.match_id}
              </a>
            ) : (
              m.match_id
            )}
          </li>
        ))}
      </ul>
    </Notice>
  );
}

/** A column header that sorts the list: click to sort by it, click again to flip the direction. */
function SortHeader({ k, sort, onSort, className, children }: { k: SortKey; sort: Sort; onSort: (k: SortKey) => void; className?: string; children: string }) {
  const active = sort.key === k;
  const Icon = !active ? ArrowUpDown : sort.dir === "asc" ? ArrowUp : ArrowDown;
  return (
    <th className={className} aria-sort={active ? (sort.dir === "asc" ? "ascending" : "descending") : undefined}>
      <button type="button" className={cx(styles.sortButton, active && styles.sorted)} onClick={() => onSort(k)}>
        {children}
        <Icon size={13} aria-hidden className={styles.sortIcon} />
      </button>
    </th>
  );
}

function MatchTable({ rows, donk, sort, onSort }: { rows: Row[]; donk: Donk | null | undefined; sort: Sort; onSort: (k: SortKey) => void }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const navigate = useNavigate();
  /** Tooltip with donk's number, so the color is never the only way to read the comparison. */
  const donkTitle = (v: number | null | undefined, text: (v: number) => string) => (v == null ? undefined : t("matches.vsDonkTitle", { value: text(v) }));
  return (
    <div className={ui.tableWrap}>
      <table className={ui.table}>
        <thead>
          <tr>
            <SortHeader k="no" className={ui.n} sort={sort} onSort={onSort}>
              {t("matches.col.no")}
            </SortHeader>
            <SortHeader k="map" sort={sort} onSort={onSort}>
              {t("matches.col.map")}
            </SortHeader>
            <SortHeader k="date" sort={sort} onSort={onSort}>
              {t("matches.col.date")}
            </SortHeader>
            <SortHeader k="score" sort={sort} onSort={onSort}>
              {t("matches.col.score")}
            </SortHeader>
            <SortHeader k="result" sort={sort} onSort={onSort}>
              {t("matches.col.result")}
            </SortHeader>
            <SortHeader k="kd" className={ui.n} sort={sort} onSort={onSort}>
              {t("matches.col.kd")}
            </SortHeader>
            <SortHeader k="duels" className={ui.n} sort={sort} onSort={onSort}>
              {t("matches.col.duels")}
            </SortHeader>
            <SortHeader k="duelWin" className={ui.c} sort={sort} onSort={onSort}>
              {t("matches.col.duelWin")}
            </SortHeader>
            <SortHeader k="crosshair" className={ui.n} sort={sort} onSort={onSort}>
              {t("matches.col.crosshair")}
            </SortHeader>
            <SortHeader k="ttd" className={ui.n} sort={sort} onSort={onSort}>
              {t("matches.col.ttd")}
            </SortHeader>
            <SortHeader k="accuracy" className={ui.c} sort={sort} onSort={onSort}>
              {t("matches.col.accuracy")}
            </SortHeader>
            <SortHeader k="topTag" sort={sort} onSort={onSort}>
              {t("matches.col.topTag")}
            </SortHeader>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const href = `/match/${encodeURIComponent(r.demo_id)}`;
            const result = r.result as "win" | "loss" | "draw";
            return (
              <tr key={r.demo_id} className={ui.clickRow} onClick={() => navigate(href)}>
                <td className={cx(ui.n, styles.no)}>
                  {/* the link keeps the row reachable by keyboard; the row click is a mouse shortcut */}
                  <Link className={ui.rowLink} to={href} onClick={(e) => e.stopPropagation()}>
                    {r.match_no}
                  </Link>
                </td>
                <td>
                  <MapBadge map={r.map} />
                </td>
                <DateCell row={r} />
                <td className={cx(styles.score, result === "win" ? ui.good : result === "loss" ? ui.bad : undefined)}>
                  {r.rounds_won}
                  <span className={styles.colon}>:</span>
                  {r.rounds_lost}
                </td>
                <td>
                  <ResultBadge result={result}>{t(`result.${result}`)}</ResultBadge>
                </td>
                <td className={ui.n}>
                  {fmt.number(r.kills)}
                  <span className={styles.slash}>/</span>
                  {fmt.number(r.deaths)}
                </td>
                <td className={ui.n}>{fmt.number(r.engaged)}</td>
                <td className={ui.c} title={donkTitle(donk?.duel_win_pct, fmt.percent)}>
                  <Meter pct={r.duel_win_pct} tone={compare(r.duel_win_pct, donk?.duel_win_pct, false)}>
                    {fmt.number(r.duel_win_pct)}
                  </Meter>
                </td>
                <td className={cx(ui.n, toneClass(compare(r.xh_deg, donk?.xh_deg, true)))} title={donkTitle(donk?.xh_deg, (v) => fmt.number(v, 1))}>
                  {fmt.number(r.xh_deg, 1)}
                </td>
                <td className={cx(ui.n, toneClass(compare(r.ttd_ms, donk?.ttd_ms, true)))} title={donkTitle(donk?.ttd_ms, fmt.ms)}>
                  {fmt.number(r.ttd_ms)}
                </td>
                <td className={ui.c} title={donkTitle(donk?.acc_pct, fmt.percent)}>
                  <Meter pct={r.acc_pct} tone={compare(r.acc_pct, donk?.acc_pct, false)}>
                    {fmt.number(r.acc_pct)}
                  </Meter>
                </td>
                <td>
                  {r.top_tag ? (
                    <span className={ui.chip}>
                      {translated(t, `tag.${r.top_tag}.label`, r.top_tag)} <b>{fmt.number(r.top_tag_n)}</b>
                    </span>
                  ) : (
                    t("common.none")
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** The match list with its search and filters; their state is in the URL (back from a review keeps it). */
function MatchList({ all, recent, donk }: { all: Row[]; recent: Recent | null | undefined; donk: Donk | null | undefined }) {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const { filters } = listFromParams(params);
  const tagLabel = (tag: string) => translated(t, `tag.${tag}.label`, tag);
  const [now] = useState(() => new Date()); // "last N days" counts from when the page opened
  const { sort, page: pageNo } = listFromParams(params);
  const rows = filterRows(all, filters, now, tagLabel);
  const page = pageOf(sortRows(rows, sort, tagLabel), pageNo);
  const onSort = (k: SortKey) => {
    const dir = sort.key === k ? (sort.dir === "asc" ? "desc" : "asc") : firstDir(k);
    const isDefault = k === DEFAULT_SORT.key && dir === DEFAULT_SORT.dir;
    setParams((p) => withParams(p, { sort: isDefault ? "" : k, dir: isDefault ? "" : dir }), { replace: true });
  };
  const onPage = (n: number) => {
    setParams((p) => withParams(p, { page: n > 1 ? String(n) : "" })); // a history step: Back returns to the previous page
    document.getElementById("match-list")?.scrollIntoView({ block: "start" });
  };
  const maps = [...new Set(all.map((r) => r.map))].sort();
  return (
    <>
      <Kpis rows={rows} total={all.length} recent={recent} />
      <MissingDemos />
      <section id="match-list" className={styles.list} aria-label={t("matches.title")}>
        <FilterBar
          maps={maps}
          filters={filters}
          onChange={(key, v) => setParams((p) => withParams(p, { [key]: v }), { replace: true })}
          onClear={() => setParams((p) => withoutFilters(p), { replace: true })}
        />
        {rows.length ? (
          <Card flush>
            <MatchTable rows={page.rows} donk={donk} sort={sort} onSort={onSort} />
          </Card>
        ) : (
          <Card>
            <EmptyState
              text={t("matches.filter.none")}
              action={
                hasFilters(filters) && (
                  <button type="button" className={ui.button} onClick={() => setParams((p) => withoutFilters(p), { replace: true })}>
                    {t("matches.filter.clear")}
                  </button>
                )
              }
            />
          </Card>
        )}
        {rows.length > 0 && <Pager page={page} total={rows.length} onPage={onPage} />}
        <p className={ui.caption}>
          {t("matches.clickHint")} {t("matches.colorHint")}
          {all.some((m) => !m.date_known) && <> {t("matches.estimatedMark")}</>}
        </p>
      </section>
    </>
  );
}

/** Matches: jkowi's analysed matches, newest first, plus recent form vs donk and FACEIT notices. */
export function Matches() {
  const { t } = useTranslation();
  const q = useMatches();
  const donk = useProgress().data?.donk;
  return (
    <div className={ui.page}>
      <PageHeader title={t("matches.title")} sub={t("matches.sub")} />
      {q.isPending ? (
        <Card>
          <Loading rows={6} />
        </Card>
      ) : q.isError ? (
        <ErrorNotice message={q.error.message} />
      ) : !q.data.matches.length ? (
        <Card>
          <EmptyState />
        </Card>
      ) : (
        <MatchList all={q.data.matches} recent={q.data.recent} donk={donk} />
      )}
    </div>
  );
}
