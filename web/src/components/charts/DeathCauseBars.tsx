import type { Format } from "../../i18n/format";
import { sharedMax, type Group, type TagBars } from "../../stats/benchmark";
import styles from "./DeathCauseBars.module.css";
import { GroupBars } from "./GroupBars";

interface Props {
  data: TagBars[]; // stats/benchmark deathTagBars()
  tagLabel: (tag: string) => string;
  groupLabel: (g: Group) => string;
  name: string; // e.g. "% of deaths by enemies"
  sample: (n: number) => string; // tooltip line, e.g. "deaths: 155"
  fmt: Format;
  columns?: number; // small multiples per row (default 2)
  chartHeight?: number;
  width?: number; // fixed total width in px (OBS views); omitted = the container's width
}

const GAP = 24;

/**
 * Death causes per group: one small bar chart per tag, all on one shared scale, each bar labelled
 * with its group (as the Streamlit page's facet rows, with group names instead of a colour legend).
 */
export function DeathCauseBars({ data, tagLabel, groupLabel, name, sample, fmt, columns = 2, chartHeight = 130, width }: Props) {
  const max = sharedMax(data);
  const cell = width != null ? Math.floor((width - GAP * (columns - 1)) / columns) : undefined;
  return (
    <div className={styles.grid} style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))`, gap: GAP, width }}>
      {data.map((d) => (
        <figure key={d.tag} className={styles.cell}>
          <figcaption className={styles.title}>{tagLabel(d.tag)}</figcaption>
          <GroupBars
            data={d.bars}
            groupLabel={groupLabel}
            value={(v) => fmt.percent(v)}
            name={name}
            sample={sample}
            fmt={fmt}
            max={max}
            axisTitle={false}
            height={chartHeight}
            width={cell}
          />
        </figure>
      ))}
    </div>
  );
}
