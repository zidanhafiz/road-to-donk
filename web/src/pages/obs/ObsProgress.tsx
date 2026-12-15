import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router";
import { useFaceit, useProgress } from "../../api/queries";
import { EloLine, MetricLine } from "../../components/charts/lazy";
import { translated } from "../../i18n/deathNote";
import { useFormat } from "../../i18n/useFormat";
import { ChartBox } from "../../obs/ChartBox";
import { progressPanels } from "../../obs/layout";
import { ObsMessage, ObsStage } from "../../obs/ObsStage";
import { progressContent } from "../../obs/views";
import {
  type DonkReference,
  type EloPoint,
  type ProgressRow,
  dateTime,
  eloPoints,
  metricPoints,
  metricValue,
  progressMetric,
  tagPoints,
} from "../../stats/progress";
import styles from "./ObsCharts.module.css";
import { ObsPanel } from "./ObsPanel";

/** Charts are drawn smaller and scaled up, so their axis text is large enough for a stream. */
const MAIN_SCALE = 1.6;
const SMALL_SCALE = 1.5;

function Content({ player, rows, donk, elo }: { player: string; rows: ProgressRow[]; donk: DonkReference | null; elo: EloPoint[] }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const [search] = useSearchParams();
  const m = progressMetric(search.get("metric"));
  const c = progressContent(rows, donk, search.get("tag"), elo);
  const { main, small } = progressPanels(c.secondary);
  const name = t(`metric.${m.id}.label`);
  const ref = donk?.[m.column];
  const data = metricPoints(rows, m, fmt);
  const tagLabel = (k: string) => translated(t, `tag.${k}.label`, k);
  const tagRef = c.tag ? donk?.death_tag_pct[c.tag] : undefined;

  return (
    <div className={styles.page}>
      <header className={styles.header}>
        <div className={styles.title}>{t("obs.progress.title", { metric: name })}</div>
        <div className={styles.sub}>
          <span>
            <span className={styles.keyLine} />
            <span className={styles.player}>{t("obs.progress.you", { player })}</span>
          </span>
          {ref != null && (
            <span>
              <span className={styles.keyDash} />
              {t("obs.progress.donk", { value: metricValue(fmt, m.id, ref) })}
            </span>
          )}
          <span>{t(`metric.${m.id}.hint`)}</span>
        </div>
      </header>
      <div className={styles.body}>
        <ObsPanel
          size={main}
          title={
            <>
              {t("progress.perMatch")} <span className={styles.hint}>· {t("progress.matchNo")}</span>
            </>
          }
        >
          {(box) =>
            data.length ? (
              <ChartBox box={box} scale={MAIN_SCALE}>
                {(s) => (
                  <MetricLine
                    data={data}
                    name={name}
                    value={(v) => metricValue(fmt, m.id, v)}
                    fmt={fmt}
                    reference={ref != null ? { value: ref, label: t("progress.donkRef", { value: metricValue(fmt, m.id, ref) }) } : null}
                    width={s.width}
                    height={s.height}
                  />
                )}
              </ChartBox>
            ) : (
              <p className={styles.message}>{t("progress.noPoints")}</p>
            )
          }
        </ObsPanel>
        {small && (
          <div className={styles.row}>
            {c.tag && (
              <ObsPanel
                size={small}
                title={
                  <>
                    {t("obs.progress.tagTitle", { tag: tagLabel(c.tag) })} <span className={styles.hint}>· {t("vsDonk.deathAxis")}</span>
                  </>
                }
              >
                {(box) => {
                  const points = tagPoints(rows, c.tag!, fmt);
                  return points.length ? (
                    <ChartBox box={box} scale={SMALL_SCALE}>
                      {(s) => (
                        <MetricLine
                          data={points}
                          name={t("progress.tagMetric", { tag: tagLabel(c.tag!) })}
                          value={(v) => metricValue(fmt, "tag", v)}
                          fmt={fmt}
                          reference={tagRef != null ? { value: tagRef, label: t("progress.donkRef", { value: metricValue(fmt, "tag", tagRef) }) } : null}
                          width={s.width}
                          height={s.height}
                        />
                      )}
                    </ChartBox>
                  ) : (
                    <p className={styles.message}>{t("progress.noPoints")}</p>
                  );
                }}
              </ObsPanel>
            )}
            {c.elo && (
              <ObsPanel size={small} title={t("progress.elo")}>
                {(box) =>
                  c.elo!.length >= 2 ? (
                    <ChartBox box={box} scale={SMALL_SCALE}>
                      {(s) => (
                        <EloLine
                          data={c.elo!}
                          fmt={fmt}
                          label={(p) => dateTime(fmt, p.at)}
                          detail={(p) => t("progress.eloDetail", { elo: fmt.number(p.elo), level: p.level ?? t("common.none") })}
                          width={s.width}
                          height={s.height}
                        />
                      )}
                    </ChartBox>
                  ) : (
                    <div>
                      <div className={styles.eloNow}>
                        {t("obs.progress.eloNow", { elo: fmt.number(c.elo![0].elo), level: c.elo![0].level ?? t("common.none") })}
                      </div>
                      <p className={styles.message}>{t("obs.progress.eloDate", { date: fmt.date(c.elo![0].at) })}</p>
                    </div>
                  )
                }
              </ObsPanel>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

/**
 * /obs/progress — one metric per match against donk's FACEIT level, for an OBS browser source. Same
 * parameters as the Progress page (?metric=&tag=); ?tag= adds that death cause's chart, and FACEIT Elo
 * is shown when it exists (left out quietly otherwise). ?transparent=1, ?lang=.
 */
export function ObsProgress() {
  const { t } = useTranslation();
  const q = useProgress();
  const faceit = useFaceit();
  // wait for Elo too (an error means no Elo), so the layout does not jump once a scene is live
  const ready = q.data && !faceit.isPending;
  return (
    <ObsStage>
      {q.isError ? (
        <ObsMessage role="alert">{t("common.error", { message: q.error.message })}</ObsMessage>
      ) : !ready ? (
        <ObsMessage role="status">{t("common.loading")}</ObsMessage>
      ) : !q.data.matches.length ? (
        <ObsMessage role="status">{t("common.noData")}</ObsMessage>
      ) : (
        <Content player={q.data.player} rows={q.data.matches} donk={q.data.donk ?? null} elo={eloPoints(faceit.data?.elo ?? [])} />
      )}
    </ObsStage>
  );
}
