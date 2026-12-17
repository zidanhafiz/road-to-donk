import { Search, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import { mapName } from "../obs/matchCard";
import { Segmented, SelectField } from "../ui";
import { cx, ui } from "../ui/helpers";
import styles from "./FilterBar.module.css";
import { DATE_STATES, type MatchFilters, PERIODS, type ParamKey, RESULTS, hasFilters } from "./list";

/** Search and filters above the match list. The parent keeps the values (in the URL). */
export function FilterBar({
  maps,
  filters: f,
  onChange,
  onClear,
}: {
  maps: string[];
  filters: MatchFilters;
  onChange: (key: ParamKey, value: string) => void;
  onClear: () => void;
}) {
  const { t } = useTranslation();
  // a map from the URL that is not in the list (yet) still shows as selected
  const mapList = f.map && !maps.includes(f.map) ? [...maps, f.map] : maps;
  return (
    <div className={cx(ui.filterBar, styles.bar)} role="search" aria-label={t("matches.filter.label")}>
      <label className={cx(ui.field, styles.search)}>
        {t("matches.filter.search")}
        <span className={styles.searchWrap}>
          <Search size={16} aria-hidden className={styles.searchIcon} />
          <input
            type="search"
            className={styles.input}
            value={f.q ?? ""}
            placeholder={t("matches.filter.searchHint")}
            onChange={(e) => onChange("q", e.target.value)}
          />
        </span>
      </label>
      <SelectField label={t("matches.filter.map")} value={f.map ?? ""} onChange={(v) => onChange("map", v)} width={150}>
        <option value="">{t("matches.filter.allMaps")}</option>
        {mapList.map((m) => (
          <option key={m} value={m}>
            {mapName(m)}
          </option>
        ))}
      </SelectField>
      <div className={ui.field}>
        <span aria-hidden>{t("matches.filter.result")}</span>
        <Segmented
          label={t("matches.filter.result")}
          value={f.result ?? ""}
          onChange={(v) => onChange("result", v)}
          options={[{ id: "", text: t("matches.filter.all") }, ...RESULTS.map((r) => ({ id: r, text: t(`result.${r}`) }))]}
        />
      </div>
      <SelectField label={t("matches.filter.period")} value={f.period ?? ""} onChange={(v) => onChange("period", v)} width={160}>
        <option value="">{t("matches.filter.allTime")}</option>
        {PERIODS.map((d) => (
          <option key={d} value={d}>
            {t("matches.filter.lastDays", { count: Number(d) })}
          </option>
        ))}
      </SelectField>
      <SelectField label={t("matches.filter.date")} value={f.date ?? ""} onChange={(v) => onChange("date", v)} width={170}>
        <option value="">{t("matches.filter.all")}</option>
        {DATE_STATES.map((d) => (
          <option key={d} value={d}>
            {t(`matches.filter.dateState.${d}`)}
          </option>
        ))}
      </SelectField>
      {hasFilters(f) && (
        <button type="button" className={cx(ui.ghost, styles.clear)} onClick={onClear}>
          <X size={14} aria-hidden />
          {t("matches.filter.clear")}
        </button>
      )}
    </div>
  );
}
