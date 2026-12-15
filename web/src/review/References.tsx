import { Ghost, LoaderCircle, MapIcon, Users } from "lucide-react";
import { useContext } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { translated } from "../i18n/deathNote";
import { useFormat } from "../i18n/useFormat";
import { cx } from "../ui/helpers";
import { type Moment, mmss } from "./model";
import s from "./references.module.css";
import {
  type RefCase,
  type RefExample,
  ReferencesContext,
  caseForMoment,
  chipOf,
  exampleWho,
  ghostable,
  groupCaseItems,
  orderedExamples,
  pctOf,
  ppOf,
  signedPp,
} from "./referenceModel";
import { ReviewText } from "./ReviewText";

/** Words of an enum of the `review` namespace (choices, levels), as the review texts use them. */
function useEnum() {
  const { t } = useTranslation("review");
  return (group: string, value: string) => String(t(`enum.${group}.${value}` as never, { defaultValue: value } as never));
}

/** The player's situation at the decision point, as one line of numbers (only what the player knew). */
function SituationLine({ c }: { c: RefCase }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const x = c.situation;
  const util = (
    [
      ["he", x.util_he],
      ["flash", x.util_flash],
      ["smoke", x.util_smoke],
      ["fire", x.util_fire],
    ] as const
  )
    .filter(([, n]) => n > 0)
    .map(([g, n]) => `${n > 1 ? `${fmt.number(n)}× ` : ""}${translated(t, `gameReview.grenade.${g}`, g)}`);
  return (
    <p className={s.situation}>
      {t("references.situation", {
        lead: fmt.number(c.lead_s, 1),
        side: x.side,
        place: x.place ?? t("references.unknownPlace"),
        own: x.alive_own,
        enemy: x.alive_enemy,
        clock: mmss(x.clock),
        mates: fmt.number(x.mates_near),
        known: fmt.number(x.enemies_known),
        util: util.length ? util.join(", ") : t("references.noUtil"),
      })}
    </p>
  );
}

/** Every choice among the similar cases with a fight: share, n, mean win chance change, survival. Few cases are grey. */
export function ChoiceTable({ c }: { c: RefCase }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const word = useEnum();
  const best = c.suggestion.status === "suggest" ? c.suggestion.best : null;
  return (
    <div className={s.tableWrap}>
      <table className={s.table} aria-label={t("references.tableAria")}>
        <thead>
          <tr>
            <th>{t("references.col.choice")}</th>
            <th className={s.n}>{t("references.col.share")}</th>
            <th className={s.n}>{t("references.col.n")}</th>
            <th className={s.n} title={t("references.col.ppTitle")}>
              {t("references.col.pp")}
            </th>
            <th className={s.n}>{t("references.col.survived")}</th>
          </tr>
        </thead>
        <tbody>
          {c.choices.map((r) => {
            const pp = ppOf(r.wp_delta);
            return (
              <tr
                key={r.choice}
                className={cx(r.few_cases && s.few, r.choice === c.own.choice && s.own, r.choice === best && s.best) || undefined}
                title={r.few_cases ? t("references.fewTitle") : undefined}
              >
                <th scope="row">
                  {word("choice", r.choice)}
                  {r.choice === c.own.choice && <span className={s.tag}>{t("references.yourChoice")}</span>}
                  {r.choice === best && <span className={cx(s.tag, s.tagBest)}>{t("references.usuallyWorked")}</span>}
                  {r.few_cases && <span className={s.tag}>{t("references.fewCases")}</span>}
                </th>
                <td className={s.n}>{`${fmt.number(pctOf(r.share))}%`}</td>
                <td className={s.n}>{fmt.number(r.n)}</td>
                <td className={cx(s.n, pp > 0 && s.up, pp < 0 && s.down)}>{signedPp(pp)}</td>
                <td className={s.n}>{`${fmt.number(pctOf(r.survived))}%`}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/**
 * The examples of a case (donk first) as ghost buttons, or links to the replay (`hrefOf`, death summary).
 * An example from another map (L3) cannot be drawn on this radar: it says so instead.
 */
export function ExampleButtons({
  examples,
  map,
  activeN,
  onPlay,
  hrefOf,
}: {
  examples: readonly RefExample[];
  map: string;
  /** the example being played as the ghost */
  activeN?: number;
  onPlay?: (n: number) => void;
  hrefOf?: (n: number) => string;
}) {
  const { t } = useTranslation();
  const word = useEnum();
  if (!examples.length || (!onPlay && !hrefOf)) return null;
  return (
    <div className={s.examples}>
      <p className={s.examplesHead}>
        <Ghost size={13} aria-hidden /> {t(examples.some((e) => ghostable(e, map)) ? "references.examples" : "references.examplesOtherMap")}
      </p>
      <ul className={s.exampleList}>
        {orderedExamples(examples).map(({ e, n }) => {
          const label = t("references.example", { who: exampleWho(t, e), choice: word("choice", e.choice), pp: signedPp(ppOf(e.wp_delta)) });
          if (!ghostable(e, map)) {
            return (
              <li key={n}>
                <span className={s.otherMap} title={t("references.otherMapTitle")}>
                  <MapIcon size={13} aria-hidden /> {`${label} · ${t("references.otherMap", { map: e.map })}`}
                </span>
              </li>
            );
          }
          const title = t("references.exampleTitle", { who: exampleWho(t, e), round: e.round });
          const on = activeN === n;
          return (
            <li key={n}>
              {hrefOf ? (
                <Link className={s.exampleBtn} to={hrefOf(n)} title={title}>
                  <Ghost size={13} aria-hidden /> {label}
                </Link>
              ) : (
                <button type="button" className={cx(s.exampleBtn, on && s.on)} aria-pressed={on} title={title} onClick={() => onPlay!(n)}>
                  <Ghost size={13} aria-hidden /> {label}
                  {on && <span className={s.playing}>{t("references.playing")}</span>}
                </button>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/**
 * One reference case in full (coaching card): what you did, your situation, the choices of similar cases
 * as a table, the suggestion (or why there is none), the avoidance line as context, the caveat, the
 * examples to play as a ghost, and the hindsight in its own box.
 */
export function ReferenceBlock({
  c,
  map,
  activeN,
  onGhost,
}: {
  c: RefCase;
  map: string;
  activeN?: number;
  onGhost?: (n: number) => void;
}) {
  const g = groupCaseItems(c.items);
  return (
    <div className={s.block}>
      <ReviewText items={g.you} />
      <SituationLine c={c} />
      <ReviewText items={g.similar} />
      {g.notEnough.length ? <ReviewText items={g.notEnough} /> : <ChoiceTable c={c} />}
      {g.suggestion.length > 0 && <ReviewText items={g.suggestion} className={s.suggestion} />}
      {g.avoidance.length > 0 && <ReviewText items={g.avoidance} className={s.context} />}
      {g.caveat.length > 0 && <ReviewText items={g.caveat} className={s.caveat} />}
      <ExampleButtons examples={c.examples} map={map} activeN={activeN} onPlay={onGhost} />
      {g.hindsight.length > 0 && <ReviewText items={g.hindsight} />}
    </div>
  );
}

/** The coaching card's references section for one moment (ReferencesContext from the replay page). */
export function CaseReferences({ moment }: { moment: Moment }) {
  const { t } = useTranslation();
  const ctx = useContext(ReferencesContext);
  const head = (
    <h3 className={s.head}>
      <Users size={12} aria-hidden /> {t("gameReview.similar")}
    </h3>
  );
  let body;
  if (!ctx) body = <p className={s.note}>{t("references.unavailable")}</p>;
  else if (moment.type !== "death") body = <p className={s.note}>{t("references.onlyDeaths")}</p>;
  else if (ctx.loading)
    body = (
      <p className={s.note} role="status">
        <LoaderCircle size={13} aria-hidden className={s.spin} /> {t("references.loading")}
      </p>
    );
  else if (ctx.error) body = <p className={s.note}>{t("references.error", { message: ctx.error })}</p>;
  else {
    const c = caseForMoment(ctx.cases, moment);
    body = c ? (
      <ReferenceBlock
        c={c}
        map={ctx.map ?? ""}
        activeN={ctx.active?.death === c.death_tick ? ctx.active.ex : undefined}
        onGhost={ctx.onGhost ? (n) => ctx.onGhost!(c, n) : undefined}
      />
    ) : (
      <p className={s.note}>{t("references.noCase")}</p>
    );
  }
  return (
    <div className={s.section} data-slot="references">
      {head}
      {body}
    </div>
  );
}

/** Compact reference of a death in the moments panel: "Pro ref: hold +21", or the status. */
export function RefChipView({ moment }: { moment: Moment }) {
  const { t } = useTranslation();
  const word = useEnum();
  const ctx = useContext(ReferencesContext);
  const c = caseForMoment(ctx?.cases, moment);
  if (!c) return null;
  const chip = chipOf(c.suggestion);
  const text =
    chip.status === "suggest"
      ? t("references.chip", { choice: word("choice", chip.best!), pp: signedPp(chip.pp!) })
      : t(chip.status === "no_clear" ? "references.chipNoClear" : "references.chipNotEnough");
  return (
    <span className={cx(s.chip, chip.status === "suggest" && s.chipSuggest)} title={t("references.chipTitle", { n: c.n })}>
      {text}
    </span>
  );
}
