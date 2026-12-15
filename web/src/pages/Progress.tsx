import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router";
import { useFaceit, useProgress } from "../api/queries";
import { EloLine, MetricLine } from "../components/charts/lazy";
import { translated } from "../i18n/deathNote";
import { useFormat } from "../i18n/useFormat";
import {
  PROGRESS_METRICS,
  dateTime,
  deathTags,
  eloPoints,
  metricPoints,
  metricValue,
  pickTag,
  progressMetric,
  tagPoints,
  type DonkReference,
  type ProgressRow,
} from "../stats/progress";
import styles from "./Progress.module.css";

/** FACEIT Elo: a chart from 2 snapshots, the current Elo from 1, otherwise how to get it. */
function Elo() {
  const { t } = useTranslation();
  const fmt = useFormat();
  const q = useFaceit();
  if (q.isPending) return <p>{t("common.loading")}</p>;
  if (q.isError) return <p role="alert">{t("common.error", { message: q.error.message })}</p>;
  const points = eloPoints(q.data.elo);
  const last = points.at(-1);
  return (
    <section className={styles.block}>
      <h2>{t("progress.elo")}</h2>
      {points.length >= 2 ? (
        <figure className={styles.chart} aria-label={t("progress.eloChart")}>
          <EloLine
            data={points}
            fmt={fmt}
            label={(p) => dateTime(fmt, p.at)}
            detail={(p) => t("progress.eloDetail", { elo: fmt.number(p.elo), level: p.level ?? t("common.none") })}
          />
        </figure>
      ) : last ? (
        <div className={styles.kpi}>
          <div className={styles.kpiLabel}>{t("progress.eloNow")}</div>
          <div className={styles.kpiValue}>{fmt.number(last.elo)}</div>
          <div className={styles.kpiSub}>
            {t("progress.eloNowHint", { date: fmt.date(last.at), level: last.level ?? t("common.none") })}
          </div>
        </div>
      ) : (
        <p className={styles.info}>{t("progress.eloMissing")}</p>
      )}
      <MissingDemos missing={q.data.missing_demos} />
    </section>
  );
}

/** FACEIT matches of the last 30 days whose demo is not here yet (same notice as the Matches page). */
function MissingDemos({ missing }: { missing: { match_id: string; started_at: string | null; faceit_url: string | null }[] }) {
  const { t } = useTranslation();
  const fmt = useFormat();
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

/** Segmented single choice (the Streamlit horizontal radio). */
function Choice<T extends string>({ label, options, value, onChange }: { label: string; options: { id: T; text: string }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div className={styles.choice} role="radiogroup" aria-label={label}>
      {options.map((o) => (
        <button
          key={o.id}
          type="button"
          role="radio"
          aria-checked={o.id === value}
          className={o.id === value ? `${styles.option} ${styles.selected}` : styles.option}
          onClick={() => onChange(o.id)}
        >
          {o.text}
        </button>
      ))}
    </div>
  );
}

function PerMatch({ rows, donk, metricId, onMetric }: { rows: ProgressRow[]; donk: DonkReference | null; metricId: string | null; onMetric: (id: string) => void }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const m = progressMetric(metricId);
  const name = t(`metric.${m.id}.label`);
  const ref = donk?.[m.column];
  const data = metricPoints(rows, m, fmt);
  return (
    <section className={styles.block}>
      <h2>{t("progress.perMatch")}</h2>
      <Choice
        label={t("progress.metricPick")}
        options={PROGRESS_METRICS.map((x) => ({ id: x.id, text: t(`metric.${x.id}.label`) }))}
        value={m.id}
        onChange={onMetric}
      />
      {data.length ? (
        <figure className={styles.chart} aria-label={name}>
          <MetricLine
            data={data}
            name={name}
            value={(v) => metricValue(fmt, m.id, v)}
            fmt={fmt}
            xLabel={t("progress.matchNo")}
            reference={ref != null ? { value: ref, label: t("progress.donkRef", { value: metricValue(fmt, m.id, ref) }) } : null}
          />
        </figure>
      ) : (
        <p className={styles.info}>{t("progress.noPoints")}</p>
      )}
      <p className={styles.caption}>
        {t("progress.caption", { metric: name, hint: t(`metric.${m.id}.hint`) })}
        {rows.some((r) => !r.date_known) && <> {t("progress.estimatedOrder")}</>}
      </p>
    </section>
  );
}

function DeathCauses({ rows, donk, tag, onTag }: { rows: ProgressRow[]; donk: DonkReference | null; tag: string | null; onTag: (tag: string) => void }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const tags = deathTags(rows, donk);
  const current = pickTag(tags, tag);
  if (!current) return null;
  const label = (k: string) => translated(t, `tag.${k}.label`, k);
  const name = t("progress.tagMetric", { tag: label(current) });
  const ref = donk?.death_tag_pct[current];
  const data = tagPoints(rows, current, fmt);
  return (
    <section className={styles.block}>
      <h2>{t("progress.deathCauses")}</h2>
      <label className={styles.select}>
        <span>{t("progress.tagPick")}</span>
        <select value={current} onChange={(e) => onTag(e.target.value)}>
          {tags.map((k) => (
            <option key={k} value={k}>
              {label(k)}
            </option>
          ))}
        </select>
      </label>
      {data.length ? (
        <figure className={styles.chart} aria-label={name}>
          <MetricLine
            data={data}
            name={name}
            value={(v) => metricValue(fmt, "tag", v)}
            fmt={fmt}
            xLabel={t("progress.matchNo")}
            reference={ref != null ? { value: ref, label: t("progress.donkRef", { value: metricValue(fmt, "tag", ref) }) } : null}
          />
        </figure>
      ) : (
        <p className={styles.info}>{t("progress.noPoints")}</p>
      )}
      <p className={styles.caption}>{t("progress.tagCaption", { desc: translated(t, `tag.${current}.desc`, current) })}</p>
    </section>
  );
}

/**
 * Progress: FACEIT Elo, metrics per match and causes of death per match, each next to donk's FACEIT
 * level. The chosen metric and tag are in the URL (?metric=&tag=), so a link or OBS source keeps them.
 */
export function Progress() {
  const { t } = useTranslation();
  const q = useProgress();
  const [params, setParams] = useSearchParams();
  const set = (key: string, value: string) =>
    setParams(
      (p) => {
        const next = new URLSearchParams(p);
        next.set(key, value);
        return next;
      },
      { replace: true },
    );
  return (
    <section>
      <h1>{t("progress.title")}</h1>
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
          <Elo />
          <PerMatch rows={q.data.matches} donk={q.data.donk} metricId={params.get("metric")} onMetric={(v) => set("metric", v)} />
          <DeathCauses rows={q.data.matches} donk={q.data.donk} tag={params.get("tag")} onTag={(v) => set("tag", v)} />
        </>
      )}
    </section>
  );
}
