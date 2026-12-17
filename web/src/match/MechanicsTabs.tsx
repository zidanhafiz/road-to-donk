import { Crosshair, Flame, HandHelping, ShieldHalf, Users } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router";
import type { Schemas } from "../api/client";
import { useMatchStats } from "../api/queries";
import type { Format } from "../i18n/format";
import type en from "../locales/en.json";
import { useFormat } from "../i18n/useFormat";
import { Card, ErrorNotice, Loading, Tabs } from "../ui";
import { type Tone, compare, cx, toneClass, ui } from "../ui/helpers";
import type { Player } from "./helpers";
import styles from "./match.module.css";
import { MECH_VIEWS, type MechView, mechView, tabSearch } from "./tabs";

type Row = Schemas["StatsRow"];
type RowKey = Row["row"];
/** A column id: its label and definition are `stats.col.<id>` (a column without a translation does not compile). */
type ColId = keyof (typeof en)["stats"]["col"];
type NumKey = { [K in keyof Row]: Row[K] extends number | null | undefined ? K : never }[keyof Row];

/**
 * A column. `value`: a rate (formatted by `unit`); `frac`: won / attempts and their percentage, coloured only from
 * min_n attempts; `kda`: K / D / A. `lower`: lower is better (true), higher is better (false), or neither (null:
 * never coloured). `minOf`: a rate over attempts (e.g. kills per clutch), coloured only from min_n of them. The
 * label and definition are `stats.col.<id>` in the locales.
 */
type Col =
  | { id: ColId; kind: "value"; key: NumKey & ColId; unit: "pct" | "ms" | "deg" | "num" | "count"; digits?: number; lower: boolean | null; minOf?: NumKey }
  | { id: ColId; kind: "frac"; won: NumKey; att: NumKey }
  | { id: "kda"; kind: "kda" };

const v = (id: NumKey & ColId, unit: "pct" | "ms" | "deg" | "num" | "count", lower: boolean | null, digits?: number, minOf?: NumKey): Col => ({
  id,
  kind: "value",
  key: id,
  unit,
  lower,
  digits,
  minOf,
});
const frac = (id: ColId, won: NumKey, att: NumKey): Col => ({ id, kind: "frac", won, att });

const VIEW_COLS: Record<MechView, Col[]> = {
  general: [
    { id: "kda", kind: "kda" },
    v("kpr", "num", false, 2),
    v("adr", "num", false),
    v("kast_pct", "pct", false),
    v("hs_kill_pct", "pct", false),
    v("multikill_pct", "pct", false),
    frac("open", "open_won", "open_att"),
    v("open_att_pct", "pct", null),
    v("survived_pct", "pct", null),
  ],
  aim: [
    v("engaged", "count", null),
    v("xh_med_deg", "deg", true, 1),
    v("ttd_med_ms", "ms", true),
    v("pct_acc_speed", "pct", false),
    v("pct_duel_win", "pct", false),
    v("acc_pct", "pct", false),
    v("first_acc_pct", "pct", false),
    v("spray_acc_pct", "pct", false),
    v("head_acc_pct", "pct", false),
    v("pct_edge", "pct", true),
  ],
  utility: [
    v("flashes_pr", "num", false, 2),
    v("enemies_per_flash", "num", false, 2, "flashes"),
    v("blind_s_per_flash", "num", false, 2, "flashes"),
    v("team_per_flash", "num", true, 2, "flashes"),
    v("flash_assists_pr", "num", false, 2),
    v("util_dmg_pr", "num", false, 1),
    v("smokes_pr", "num", null, 2),
    v("he_pr", "num", null, 2),
    v("fire_pr", "num", null, 2),
    v("util_at_death", "num", true, 2),
  ],
  trades: [
    v("trade_kills_pr", "num", false, 2),
    v("trade_ms", "ms", true),
    frac("trade_chance", "trade_chances_won", "trade_chances"),
    v("traded_death_pct", "pct", null),
  ],
  clutches: [
    frac("clutch", "clutch_won", "clutch_att"),
    frac("clutch_1", "clutch_1_won", "clutch_1_att"),
    frac("clutch_2", "clutch_2_won", "clutch_2_att"),
    frac("clutch_3p", "clutch_3p_won", "clutch_3p_att"),
    v("clutch_kills_per", "num", false, 2, "clutch_att"),
    v("clutch_saved", "count", null),
  ],
};

const VIEW_ICON = { general: Users, aim: Crosshair, utility: Flame, trades: HandHelping, clutches: ShieldHalf } as const;

/** A dot in the group colour before a row, as in the charts. */
const ROW_DOT: Record<RowKey, string> = {
  this_match: "var(--c-jkowi)",
  other_matches: "var(--c-jkowi)",
  donk_faceit_map: "var(--c-donk-faceit)",
  donk_faceit: "var(--c-donk-faceit)",
  donk_pro: "var(--c-donk-pro)",
};

const pctOf = (won: number | null | undefined, att: number | null | undefined) => (won == null || !att ? null : (won / att) * 100);

function valueText(fmt: Format, c: Extract<Col, { kind: "value" }>, x: number | null | undefined): string {
  if (c.unit === "pct") return fmt.percent(x, c.digits ?? 0);
  if (c.unit === "ms") return fmt.ms(x == null ? x : Math.round(x));
  if (c.unit === "deg") return x == null ? fmt.number(x) : `${fmt.number(x, c.digits ?? 1)}°`;
  return fmt.number(x, c.digits ?? 0);
}

/** One cell: its text and, for this match only, its tone against the compared donk row. */
function cell(fmt: Format, c: Col, r: Row, ref: Row | undefined, mine: boolean, minN: number): { text: ReactNode; tone?: Tone } {
  if (c.kind === "kda") return { text: `${fmt.number(r.kills)} / ${fmt.number(r.deaths)} / ${fmt.number(r.assists)}` };
  if (c.kind === "frac") {
    const won = r[c.won] as number | null;
    const att = r[c.att] as number | null;
    if (att == null) return { text: fmt.number(null) };
    const pct = pctOf(won, att);
    const text = att ? `${fmt.number(won)}/${fmt.number(att)} · ${fmt.percent(pct)}` : "0/0";
    const refPct = ref ? pctOf(ref[c.won] as number | null, ref[c.att] as number | null) : null;
    return { text, tone: mine && att >= minN ? compare(pct, refPct, false) : undefined };
  }
  const x = r[c.key] as number | null;
  const enough = c.minOf == null || ((r[c.minOf] as number | null) ?? 0) >= minN;
  return { text: valueText(fmt, c, x), tone: mine && enough && c.lower != null ? compare(x, ref?.[c.key] as number | null, c.lower) : undefined };
}

/** The table of one view: one row per comparison group, this match first and coloured against donk. */
export function StatsTable({ stats, view }: { stats: Schemas["MatchStats"]; view: MechView }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const ref = stats.rows.find((r) => r.row === stats.compare_row);
  const cols = VIEW_COLS[view];
  return (
    <div className={cx(ui.tableWrap, styles.inset)}>
      <table className={ui.table}>
        <thead>
          <tr>
            <th>{t("matchReview.compareCol")}</th>
            {cols.map((c) => (
              <th key={c.id} className={ui.n} title={t(`stats.col.${c.id}.desc`)}>
                {t(`stats.col.${c.id}.label`)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {stats.rows.map((r) => {
            const mine = r.row === "this_match";
            return (
              <tr key={r.row} className={mine ? ui.highlightRow : r.row === stats.compare_row ? styles.refRow : undefined}>
                <th scope="row">
                  <span className={styles.rowDot} style={{ background: ROW_DOT[r.row], opacity: r.row === "other_matches" || r.row === "donk_pro" ? 0.5 : 1 }} />
                  {t(`compare.${r.row}`, { map: stats.map })}
                  <span className={styles.rowSub}>
                    {r.matches > 1 ? t("stats.rowSub", { matches: fmt.number(r.matches), rounds: fmt.number(r.rounds) }) : t("stats.rowSubOne", { rounds: fmt.number(r.rounds) })}
                  </span>
                </th>
                {cols.map((c) => {
                  const { text, tone } = cell(fmt, c, r, ref, mine, stats.min_n);
                  return (
                    <td key={c.id} className={cx(ui.n, toneClass(tone))}>
                      {text}
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** The Mechanics tab: General, Aim, Utility, Trades and Clutches (?view=), each a table vs your usual and donk. */
export function MechanicsTabs({ demoId, player }: { demoId: string; player: Player }) {
  const { t } = useTranslation();
  const [search, setSearch] = useSearchParams();
  const view = mechView(search);
  const q = useMatchStats(demoId, player);
  const select = (x: MechView) => setSearch(new URLSearchParams(tabSearch(search, "mechanics", x)), { replace: true });

  let body: ReactNode;
  if (q.isError) body = <ErrorNotice message={t("stats.error", { message: q.error.message })} />;
  else if (!q.data) body = <Loading rows={6} />;
  else {
    const s = q.data;
    const refName = s.compare_row ? t(`compare.${s.compare_row}`, { map: s.map }) : null;
    body = (
      <>
        <StatsTable stats={s} view={view} />
        <p className={ui.caption}>
          {refName ? t("stats.comparedWith", { row: refName }) : t("stats.noCompare")} {t(`stats.caption.${view}`)}
          {VIEW_COLS[view].some((c) => c.kind === "frac") && <> {t("stats.fewAttempts", { n: s.min_n })}</>}
        </p>
      </>
    );
  }
  return (
    <Tabs
      label={t("stats.views.label")}
      value={view}
      onChange={select}
      tabs={MECH_VIEWS.map((x) => ({ id: x, text: t(`stats.views.${x}`), icon: VIEW_ICON[x] }))}
    >
      <Card title={t(`stats.views.${view}`)} icon={VIEW_ICON[view]}>
        {body}
      </Card>
    </Tabs>
  );
}
