import { Crosshair, Skull } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router";
import type { BenchmarkFilters } from "../api/queries";
import { useBenchmark } from "../api/queries";
import { DeathCauseBars, GroupBars } from "../components/charts/lazy";
import { CHART } from "../components/charts/theme";
import { translated } from "../i18n/deathNote";
import { useFormat } from "../i18n/useFormat";
import {
  APPEARS,
  PANELS,
  TABLE_COLUMNS,
  WEAPONS,
  deathTagBars,
  filtersFromParams,
  panelBars,
  withFilter,
  type Group,
  type GroupDeathRates,
  type GroupMechanics,
} from "../stats/benchmark";
import { Card, EmptyState, ErrorNotice, Loading, Notice, PageHeader, SelectField } from "../ui";
import { cx, ui } from "../ui/helpers";
import styles from "./VsDonk.module.css";

function Select({ label, value, options, onChange }: { label: string; value: string; options: { id: string; text: string }[]; onChange: (v: string) => void }) {
  return (
    <SelectField label={label} value={value} onChange={onChange} width={200}>
      {options.map((o) => (
        <option key={o.id} value={o.id}>
          {o.text}
        </option>
      ))}
    </SelectField>
  );
}

function Filters({ maps, f, onChange }: { maps: string[]; f: BenchmarkFilters; onChange: (key: keyof BenchmarkFilters, v: string) => void }) {
  const { t } = useTranslation();
  const all = { id: "", text: t("vsDonk.filter.all") };
  // a map from the URL that has no data yet still shows as selected
  const mapList = f.map && !maps.includes(f.map) ? [...maps, f.map] : maps;
  return (
    <div className={ui.filterBar} role="group" aria-label={t("vsDonk.filters")}>
      <Select label={t("vsDonk.filter.map")} value={f.map ?? ""} options={[all, ...mapList.map((m) => ({ id: m, text: m }))]} onChange={(v) => onChange("map", v)} />
      <Select
        label={t("vsDonk.filter.weapon")}
        value={f.weapon ?? ""}
        options={[all, ...WEAPONS.map((w) => ({ id: w, text: t(`vsDonk.weapon.${w}`) }))]}
        onChange={(v) => onChange("weapon", v)}
      />
      <Select
        label={t("vsDonk.filter.appear")}
        value={f.appear ?? ""}
        options={[all, ...APPEARS.map((a) => ({ id: a, text: t(`vsDonk.appear.${a}`) }))]}
        onChange={(v) => onChange("appear", v)}
      />
    </div>
  );
}

function Mechanics({ rows }: { rows: GroupMechanics[] }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const groupLabel = (g: Group) => t(`group.${g}`);
  return (
    <>
      <div className={styles.panels}>
        {PANELS.map((p) => {
          const name = t(`metric.${p.metric}.label`);
          return (
            <figure key={p.column} className={styles.panel} aria-label={name}>
              <figcaption className={styles.panelTitle}>
                <strong>{name}</strong> · {t(`metric.${p.metric}.hint`)}
              </figcaption>
              <GroupBars
                data={panelBars(rows, p.column)}
                groupLabel={groupLabel}
                value={(v) => fmt.number(v, p.digits)}
                name={name}
                sample={(n) => t("vsDonk.duelsN", { n: fmt.number(n) })}
                fmt={fmt}
              />
            </figure>
          );
        })}
      </div>
      <p className={ui.caption}>{t("vsDonk.caption")}</p>
      <h3 className={styles.tableTitle}>{t("vsDonk.tableTitle")}</h3>
      <div className={cx(ui.tableWrap, styles.inset)}>
        <table className={ui.table}>
          <thead>
            <tr>
              <th>{t("vsDonk.col.group")}</th>
              {TABLE_COLUMNS.map((c) => (
                <th key={c.column} className={ui.n} title={c.column}>
                  {t(`vsDonk.col.${c.column}`)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.group}>
                <th scope="row" className={styles.groupCell}>
                  <span className={styles.swatch} style={{ background: CHART.group[r.group] }} />
                  {groupLabel(r.group)}
                </th>
                {TABLE_COLUMNS.map((c) => (
                  <td key={c.column} className={ui.n}>
                    {fmt.number(r[c.column], c.digits)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function DeathCauses({ rows, filtered }: { rows: GroupDeathRates[]; filtered: boolean }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const groupLabel = (g: Group) => t(`group.${g}`);
  const data = deathTagBars(rows);
  return (
    <Card title={t("vsDonk.deathCauses")} icon={Skull}>
      {data.length ? (
        <>
          <p className={styles.intro}>
            {t("vsDonk.deathIntro")}{" "}
            {t("vsDonk.deathCounts", { list: data[0].bars.map((b) => `${groupLabel(b.group)} ${fmt.number(b.n)}`).join(" · ") })}
          </p>
          <DeathCauseBars
            data={data}
            tagLabel={(k) => translated(t, `tag.${k}.label`, k)}
            groupLabel={groupLabel}
            name={t("vsDonk.deathAxis")}
            sample={(n) => t("vsDonk.deathsN", { n: fmt.number(n) })}
            fmt={fmt}
          />
        </>
      ) : (
        <Notice>
          <p>{t("vsDonk.noDeaths")}</p>
        </Notice>
      )}
      {filtered && <p className={ui.caption}>{t("vsDonk.filterNote")}</p>}
    </Card>
  );
}

/**
 * Me vs donk: mechanics (crosshair error, time-to-damage, first-shot accuracy, duels won) and causes of
 * death for jkowi, donk on FACEIT and donk in tournaments. Filters live in the URL (?map=&weapon=&appear=).
 */
export function VsDonk() {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const f = filtersFromParams(params);
  // The map list comes from the unfiltered result (cached), so the filters stay on screen while a
  // filtered result loads.
  const all = useBenchmark({});
  const q = useBenchmark(f);
  return (
    <div className={ui.page}>
      <PageHeader title={t("vsDonk.title")} sub={t("vsDonk.sub")}>
        {all.data?.maps.length ? <Filters maps={all.data.maps} f={f} onChange={(key, v) => setParams((p) => withFilter(p, key, v), { replace: true })} /> : null}
      </PageHeader>
      {all.isPending ? (
        <Card>
          <Loading rows={5} />
        </Card>
      ) : all.isError ? (
        <ErrorNotice message={all.error.message} />
      ) : !all.data.maps.length ? (
        <Card>
          <EmptyState />
        </Card>
      ) : q.isPending ? (
        <Card>
          <Loading rows={5} />
        </Card>
      ) : q.isError ? (
        <ErrorNotice message={q.error.message} />
      ) : (
        <>
          <Card title={t("vsDonk.mechanics")} icon={Crosshair}>
            {q.data.mechanics.length ? (
              <Mechanics rows={q.data.mechanics} />
            ) : (
              <Notice>
                <p>{t("vsDonk.noDuels")}</p>
              </Notice>
            )}
          </Card>
          {/* the Streamlit page stops after "no duels"; the causes of death only use the map filter, so they stay */}
          <DeathCauses rows={q.data.death_rates} filtered={!!(f.weapon || f.appear)} />
        </>
      )}
    </div>
  );
}
