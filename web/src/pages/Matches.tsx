import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router";
import type { Schemas } from "../api/client";
import { useFaceit, useMatches } from "../api/queries";
import { translated } from "../i18n/deathNote";
import type { Format } from "../i18n/format";
import { useFormat } from "../i18n/useFormat";
import styles from "./Matches.module.css";

type Row = Schemas["MatchRow"];
type Recent = Schemas["RecentForm"];

/** "+12" / "-8": the sign is always shown, so the comparison reads at a glance. */
const signed = (fmt: Format, v: number) => (v > 0 ? "+" : "") + fmt.number(v);

function Kpi({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: "better" | "worse" }) {
  return (
    <div className={styles.kpi}>
      <div className={styles.kpiLabel}>{label}</div>
      <div className={styles.kpiValue}>{value}</div>
      {sub && <div className={`${styles.kpiSub} ${tone ? styles[tone] : ""}`}>{sub}</div>}
    </div>
  );
}

function Kpis({ count, recent }: { count: number; recent: Recent | null | undefined }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const faceit = useFaceit();
  const elo = faceit.data?.elo ?? [];
  const last = elo.at(-1);
  const prev = elo.at(-2);

  const ttdDelta = recent?.ttd_ms != null && recent.donk_ttd_ms != null ? recent.ttd_ms - recent.donk_ttd_ms : null;
  const accDelta = recent?.acc_pct != null && recent.donk_acc_pct != null ? recent.acc_pct - recent.donk_acc_pct : null;
  const n = recent?.matches ?? 0;

  return (
    <div className={styles.kpis}>
      <Kpi label={t("matches.analysed")} value={fmt.number(count)} />
      <Kpi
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
      <Kpi
        label={t("matches.ttdRecent", { n })}
        value={fmt.ms(recent?.ttd_ms)}
        sub={ttdDelta != null ? t("matches.vsDonkMs", { delta: signed(fmt, ttdDelta) }) : undefined}
        tone={ttdDelta == null ? undefined : ttdDelta <= 0 ? "better" : "worse"} // lower is better
      />
      <Kpi
        label={t("matches.accRecent", { n })}
        value={fmt.percent(recent?.acc_pct)}
        sub={accDelta != null ? t("matches.vsDonkPoints", { delta: signed(fmt, accDelta) }) : undefined}
        tone={accDelta == null ? undefined : accDelta >= 0 ? "better" : "worse"}
      />
    </div>
  );
}

function MissingDemos() {
  const { t } = useTranslation();
  const fmt = useFormat();
  const missing = useFaceit().data?.missing_demos ?? [];
  if (!missing.length) return null;
  return (
    <div className={styles.notice} role="status">
      {t("matches.missing", { count: missing.length })}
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
    </div>
  );
}

function MatchTable({ rows }: { rows: Row[] }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const navigate = useNavigate();
  const resultClass = { win: styles.win, loss: styles.loss, draw: styles.draw } as Record<string, string>;
  return (
    <div className={styles.tableWrap}>
      <table className={styles.table}>
        <thead>
          <tr>
            <th className={styles.n}>{t("matches.col.no")}</th>
            <th>{t("matches.col.date")}</th>
            <th>{t("matches.col.map")}</th>
            <th>{t("matches.col.score")}</th>
            <th>{t("matches.col.result")}</th>
            <th className={styles.n}>{t("matches.col.kd")}</th>
            <th className={styles.n}>{t("matches.col.duels")}</th>
            <th className={styles.n}>{t("matches.col.duelWin")}</th>
            <th className={styles.n}>{t("matches.col.crosshair")}</th>
            <th className={styles.n}>{t("matches.col.ttd")}</th>
            <th className={styles.n}>{t("matches.col.accuracy")}</th>
            <th>{t("matches.col.topTag")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const href = `/match/${encodeURIComponent(r.demo_id)}`;
            const result = r.result as "win" | "loss" | "draw";
            return (
              <tr key={r.demo_id} className={styles.row} onClick={() => navigate(href)}>
                <td className={styles.n}>
                  {/* the link keeps the row reachable by keyboard; the row click is a mouse shortcut */}
                  <Link className={styles.rowLink} to={href} onClick={(e) => e.stopPropagation()}>
                    {r.match_no}
                  </Link>
                </td>
                <td title={r.date_known ? undefined : t("common.estimatedDate")}>
                  {r.date_known ? "" : "~"}
                  {fmt.date(r.date)}
                </td>
                <td>{r.map}</td>
                <td>
                  {r.rounds_won}-{r.rounds_lost}
                </td>
                <td className={resultClass[result]}>{t(`result.${result}`)}</td>
                <td className={styles.n}>
                  {fmt.number(r.kills)}/{fmt.number(r.deaths)}
                </td>
                <td className={styles.n}>{fmt.number(r.engaged)}</td>
                <td className={styles.n}>{fmt.number(r.duel_win_pct)}</td>
                <td className={styles.n}>{fmt.number(r.xh_deg, 1)}</td>
                <td className={styles.n}>{fmt.number(r.ttd_ms)}</td>
                <td className={styles.n}>{fmt.number(r.acc_pct)}</td>
                <td className={styles.tag}>
                  {r.top_tag ? `${translated(t, `tag.${r.top_tag}.label`, r.top_tag)} (${fmt.number(r.top_tag_n)})` : t("common.none")}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** Matches: jkowi's analysed matches, newest first, plus recent form vs donk and FACEIT notices. */
export function Matches() {
  const { t } = useTranslation();
  const q = useMatches();
  return (
    <section>
      <h1>{t("matches.title")}</h1>
      {q.isPending ? (
        <p>{t("common.loading")}</p>
      ) : q.isError ? (
        <p role="alert">{t("common.error", { message: q.error.message })}</p>
      ) : !q.data.matches.length ? (
        <p>
          <Link to="/ingest">{t("common.noData")}</Link>
        </p>
      ) : (
        <>
          <Kpis count={q.data.matches.length} recent={q.data.recent} />
          <MissingDemos />
          <p className={styles.caption}>
            {t("matches.clickHint")}
            {q.data.matches.some((m) => !m.date_known) && <> {t("matches.estimatedMark", { note: t("common.estimatedDate") })}</>}
          </p>
          <MatchTable rows={q.data.matches} />
        </>
      )}
    </section>
  );
}
