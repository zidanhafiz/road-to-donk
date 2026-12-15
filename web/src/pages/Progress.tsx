import { Skull, TrendingUp, Trophy } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router";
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
  type ProgressMetricId,
  type ProgressRow,
} from "../stats/progress";
import { Card, EmptyState, ErrorNotice, Loading, Notice, PageHeader, Segmented, SelectField, StatTile } from "../ui";
import { compare, ui } from "../ui/helpers";
import styles from "./Progress.module.css";

/** Metrics where a smaller number is the better one (times, angles). */
const LOWER_IS_BETTER: ReadonlySet<ProgressMetricId> = new Set(["ttd", "crosshair"]);

/** FACEIT Elo: a chart from 2 snapshots, the current Elo from 1, otherwise how to get it. */
function Elo() {
  const { t } = useTranslation();
  const fmt = useFormat();
  const q = useFaceit();
  let body;
  if (q.isPending) body = <Loading />;
  else if (q.isError) body = <ErrorNotice message={q.error.message} />;
  else {
    const points = eloPoints(q.data.elo);
    const last = points.at(-1);
    body = (
      <>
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
          <div className={styles.eloNow}>
            <StatTile
              label={t("progress.eloNow")}
              value={fmt.number(last.elo)}
              sub={t("progress.eloNowHint", { date: fmt.date(last.at), level: last.level ?? t("common.none") })}
            />
          </div>
        ) : (
          <Notice>
            <p>{t("progress.eloMissing")}</p>
          </Notice>
        )}
        <MissingDemos missing={q.data.missing_demos} />
      </>
    );
  }
  return (
    <Card title={t("progress.elo")} icon={Trophy}>
      {body}
    </Card>
  );
}

/** FACEIT matches of the last 30 days whose demo is not here yet (same notice as the Matches page). */
function MissingDemos({ missing }: { missing: { match_id: string; started_at: string | null; faceit_url: string | null }[] }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  if (!missing.length) return null;
  return (
    <Notice tone="warning" role="status" className={styles.spaced}>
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

function PerMatch({ rows, donk, metricId, onMetric }: { rows: ProgressRow[]; donk: DonkReference | null; metricId: string | null; onMetric: (id: string) => void }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const m = progressMetric(metricId);
  const name = t(`metric.${m.id}.label`);
  const ref = donk?.[m.column];
  const data = metricPoints(rows, m, fmt);
  const latest = data.filter((p) => p.v != null).at(-1);
  return (
    <Card title={t("progress.perMatch")} icon={TrendingUp}>
      <div className={styles.controls}>
        <Segmented
          label={t("progress.metricPick")}
          options={PROGRESS_METRICS.map((x) => ({ id: x.id, text: t(`metric.${x.id}.label`) }))}
          value={m.id}
          onChange={onMetric}
        />
      </div>
      {data.length ? (
        <>
          {latest?.v != null && (
            <div className={styles.summary}>
              <StatTile
                label={t("progress.latest", { no: latest.x })}
                value={metricValue(fmt, m.id, latest.v)}
                sub={ref != null ? t("progress.donkRef", { value: metricValue(fmt, m.id, ref) }) : undefined}
                tone={compare(latest.v, ref, LOWER_IS_BETTER.has(m.id))}
              />
            </div>
          )}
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
        </>
      ) : (
        <Notice>
          <p>{t("progress.noPoints")}</p>
        </Notice>
      )}
      <p className={ui.caption}>
        {t("progress.caption", { metric: name, hint: t(`metric.${m.id}.hint`) })}
        {rows.some((r) => !r.date_known) && <> {t("progress.estimatedOrder")}</>}
      </p>
    </Card>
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
    <Card
      title={t("progress.deathCauses")}
      icon={Skull}
      actions={
        <SelectField ariaLabel={t("progress.tagPick")} value={current} onChange={onTag} width={280}>
          {tags.map((k) => (
            <option key={k} value={k}>
              {label(k)}
            </option>
          ))}
        </SelectField>
      }
    >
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
        <Notice>
          <p>{t("progress.noPoints")}</p>
        </Notice>
      )}
      <p className={ui.caption}>{t("progress.tagCaption", { desc: translated(t, `tag.${current}.desc`, current) })}</p>
    </Card>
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
    <div className={ui.page}>
      <PageHeader title={t("progress.title")} sub={t("progress.sub")} />
      {q.isPending ? (
        <Card>
          <Loading rows={5} />
        </Card>
      ) : q.isError ? (
        <ErrorNotice message={q.error.message} />
      ) : !q.data.matches.length ? (
        <Card>
          <EmptyState />
        </Card>
      ) : (
        <>
          <PerMatch rows={q.data.matches} donk={q.data.donk} metricId={params.get("metric")} onMetric={(v) => set("metric", v)} />
          <DeathCauses rows={q.data.matches} donk={q.data.donk} tag={params.get("tag")} onTag={(v) => set("tag", v)} />
          <Elo />
        </>
      )}
    </div>
  );
}
