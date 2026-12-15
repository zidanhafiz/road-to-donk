import type { TFunction } from "i18next";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router";
import type { BenchmarkFilters } from "../../api/queries";
import { useBenchmark } from "../../api/queries";
import { GroupBars } from "../../components/charts/lazy";
import { CHART } from "../../components/charts/theme";
import { translated } from "../../i18n/deathNote";
import { useFormat } from "../../i18n/useFormat";
import { ChartBox } from "../../obs/ChartBox";
import { VS_PANEL, VS_TABLE_PX } from "../../obs/layout";
import { mapName } from "../../obs/matchCard";
import { ObsMessage, ObsStage } from "../../obs/ObsStage";
import {
  type Group,
  type GroupDeathRates,
  type GroupMechanics,
  PANELS,
  deathTagBars,
  filtersFromParams,
  panelBars,
} from "../../stats/benchmark";
import styles from "./ObsCharts.module.css";
import { ObsPanel } from "./ObsPanel";

/** The bar charts are drawn smaller and scaled up, so their text is large enough for a stream. */
const SCALE = 1.5;

/** "Map: Nuke · Weapon: rifle · Enemy appeared: all", in the UI language. */
function filterLine(t: TFunction, f: BenchmarkFilters): string {
  const all = t("vsDonk.filter.all");
  return t("obs.vsDonk.filters", {
    map: `${t("vsDonk.filter.map")}: ${f.map ? mapName(f.map) : all}`,
    weapon: `${t("vsDonk.filter.weapon")}: ${f.weapon ? t(`vsDonk.weapon.${f.weapon}`) : all}`,
    appear: `${t("vsDonk.filter.appear")}: ${f.appear ? t(`vsDonk.appear.${f.appear}`) : all}`,
  });
}

/** Causes of death as a table: one row per group (labelled, with its colour swatch), one column per tag. */
export function DeathTable({ rows, filtered }: { rows: GroupDeathRates[]; filtered: boolean }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const data = deathTagBars(rows);
  if (!data.length) return <p className={styles.message}>{t("vsDonk.noDeaths")}</p>;
  const groups = data[0].bars;
  return (
    <table className={styles.table}>
      <thead>
        <tr>
          <th scope="col">
            {t("obs.vsDonk.deaths")}
            <span className={styles.small}>{filtered ? `${t("obs.vsDonk.deathsSub")} · ${t("obs.vsDonk.mapOnly")}` : t("obs.vsDonk.deathsSub")}</span>
          </th>
          {data.map((d) => (
            <th key={d.tag} scope="col">
              {translated(t, `tag.${d.tag}.label`, d.tag)}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {groups.map((g, i) => (
          <tr key={g.group}>
            <th scope="row">
              <span className={styles.swatch} style={{ background: CHART.group[g.group] }} />
              {t(`group.${g.group}`)}
              <span className={styles.inlineSmall}>{t("obs.vsDonk.deathsN", { n: fmt.number(g.n) })}</span>
            </th>
            {data.map((d) => (
              <td key={d.tag}>{fmt.percent(d.bars[i].v)}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Content({ f, mechanics, deaths }: { f: BenchmarkFilters; mechanics: GroupMechanics[]; deaths: GroupDeathRates[] }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const groupLabel = (g: Group) => t(`group.${g}`);
  const duels = panelBars(mechanics, PANELS[0].column)
    .map((b) => `${groupLabel(b.group)} ${fmt.number(b.n)}`)
    .join(" · ");
  return (
    <div className={styles.page}>
      <header className={styles.header}>
        <div className={styles.title}>{t("vsDonk.title")}</div>
        <div className={styles.sub}>
          <span>{filterLine(t, f)}</span>
          {mechanics.length > 0 && <span>{t("obs.vsDonk.duels", { list: duels })}</span>}
        </div>
      </header>
      <div className={styles.body}>
        {mechanics.length ? (
          <div className={styles.grid}>
            {PANELS.map((p) => {
              const name = t(`metric.${p.metric}.label`);
              return (
                <ObsPanel
                  key={p.column}
                  size={VS_PANEL}
                  title={
                    <>
                      {name} <span className={styles.hint}>· {t(`metric.${p.metric}.hint`)}</span>
                    </>
                  }
                >
                  {(box) => (
                    <ChartBox box={box} scale={SCALE}>
                      {(s) => (
                        <GroupBars
                          data={panelBars(mechanics, p.column)}
                          groupLabel={groupLabel}
                          value={(v) => fmt.number(v, p.digits)}
                          name={name}
                          sample={(n) => t("vsDonk.duelsN", { n: fmt.number(n) })}
                          fmt={fmt}
                          axisTitle={false}
                          width={s.width}
                          height={s.height}
                        />
                      )}
                    </ChartBox>
                  )}
                </ObsPanel>
              );
            })}
          </div>
        ) : (
          <p className={styles.message}>{t("vsDonk.noDuels")}</p>
        )}
        <section className={styles.panel} style={{ height: VS_TABLE_PX }}>
          <DeathTable rows={deaths} filtered={!!(f.weapon || f.appear)} />
        </section>
      </div>
    </div>
  );
}

/**
 * /obs/vs-donk — jkowi vs donk (FACEIT, tournament): the four mechanics panels and the causes of death,
 * for an OBS browser source. Same filters as the Me vs donk page (?map=&weapon=&appear=), plus
 * ?transparent=1 and ?lang=.
 */
export function ObsVsDonk() {
  const { t } = useTranslation();
  const [search] = useSearchParams();
  const f = filtersFromParams(search);
  const q = useBenchmark(f);
  return (
    <ObsStage>
      {q.isError ? (
        <ObsMessage role="alert">{t("common.error", { message: q.error.message })}</ObsMessage>
      ) : q.isPending ? (
        <ObsMessage role="status">{t("common.loading")}</ObsMessage>
      ) : !q.data.maps.length ? (
        <ObsMessage role="status">{t("common.noData")}</ObsMessage>
      ) : (
        <Content f={f} mechanics={q.data.mechanics} deaths={q.data.death_rates} />
      )}
    </ObsStage>
  );
}
