import { type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import type { Schemas } from "../api/client";
import { type Lang, useCoach, useCoachMutation } from "../api/queries";
import { useFormat } from "../i18n/useFormat";
import { CopyGoto } from "./CopyGoto";
import { coachError, dateTime, localizeCost, paragraphs, replayHref } from "./helpers";
import type { LinkCtx } from "./MatchSections";
import styles from "./match.module.css";

type CoachResult = Schemas["CoachResult"];
type Death = Schemas["Death"];

/** A saved review: summary, mistakes, moments to rewatch, drills, and how it was made. Model text is plain text. */
export function CoachReview({ result, deaths, ctx }: { result: CoachResult; deaths: Death[]; ctx: LinkCtx }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const byRank = new Map(deaths.map((d) => [d.rank, d]));
  const r = result.review;
  return (
    <>
      {result.stale && <p className={styles.notice}>{t("coach.stale")}</p>}
      {!result.passed && (
        <div className={styles.warning} role="alert">
          {t("coach.notPassed")}
          <ul>
            {result.problems.map((p, i) => (
              <li key={i}>{p}</li>
            ))}
          </ul>
        </div>
      )}
      {paragraphs(r.summary).map((p, i) => (
        <p key={i}>{p}</p>
      ))}

      <h3>{t("coach.mistakes")}</h3>
      <ol>
        {r.mistakes.map((m, i) => (
          <li key={i}>
            <b>{m.title}</b>
            {m.death_ranks.length > 0 && ` ${t("coach.deathRefs", { refs: m.death_ranks.map((n) => `#${n}`).join(", ") })}`}.{" "}
            {m.explanation}
          </li>
        ))}
      </ol>

      <h3>{t("coach.moments")}</h3>
      <div className={styles.cards}>
        {r.moments.map((m, i) => (
          <div key={i} className={styles.card}>
            <p className={styles.head}>
              {t("matchReview.deathHead", { rank: m.death_rank, round: m.round, time: byRank.get(m.death_rank)?.time ?? "?" })}
            </p>
            <div>
              <p>{m.what_to_watch}</p>
              <CopyGoto tick={m.goto_tick} />
            </div>
            <Link
              className={styles.button}
              to={replayHref(ctx.demoId, m.round, m.goto_tick, ctx.player, ctx.lang)}
              title={t("matchReview.radarTitle")}
            >
              {t("matchReview.radar")}
            </Link>
          </div>
        ))}
      </div>

      <h3>{t("coach.drills")}</h3>
      <ul>
        {r.drills.map((d, i) => (
          <li key={i}>
            <b>{d.name}</b> ({t("coach.drillFor", { mistake: d.for_mistake })}). {d.how}
          </li>
        ))}
      </ul>

      <p className={styles.caption}>
        {t("coach.meta", {
          model: result.model,
          fallback: result.fallback_models.length ? t("coach.fallback", { models: result.fallback_models.join(", ") }) : "",
          attempts: fmt.number(result.attempts),
          tokensIn: fmt.number(result.input_tokens),
          tokensOut: fmt.number(result.output_tokens),
          date: dateTime(result.created_at, fmt),
        })}{" "}
        {t("coach.checked")}
      </p>
    </>
  );
}

/**
 * The "AI coach review" section: the saved review in the UI language (free), or a button to make one.
 * Making or remaking a review is a PAID Claude API call, so it only happens after an explicit in-page
 * confirmation that shows the cost.
 */
export function CoachSection({ deaths, ctx }: { deaths: Death[]; ctx: LinkCtx }) {
  const { t, i18n } = useTranslation();
  const fmt = useFormat();
  const lang: Lang = i18n.language === "id" ? "id" : "en";
  const other: Lang = lang === "id" ? "en" : "id";
  const q = useCoach(ctx.demoId, lang, ctx.player);
  const otherQ = useCoach(q.data && !q.data.result ? ctx.demoId : undefined, other, ctx.player);
  const make = useCoachMutation(ctx.demoId, lang, ctx.player);
  const [asking, setAsking] = useState(false); // create: the confirmation step is open
  const [regenOk, setRegenOk] = useState(false); // regenerate: the paid checkbox is ticked

  const run = (force: boolean) => {
    make.mutate(
      { force },
      {
        onSettled: () => {
          setAsking(false);
          setRegenOk(false);
        },
      },
    );
  };

  let body: ReactNode;
  if (q.isPending) body = <p>{t("common.loading")}</p>;
  else if (q.isError) body = <p role="alert">{t("common.error", { message: q.error.message })}</p>;
  else {
    const s = q.data;
    const cost = s.cost_hint ? localizeCost(s.cost_hint, fmt) : t("coach.paid");
    if (!s.result) {
      body = (
        <>
          <p>{t("coach.noReview")}</p>
          {otherQ.data?.result && (
            <p className={styles.notice}>{t("coach.otherLang", { language: t(`app.languages.${other}`) })}</p>
          )}
          {!s.available ? (
            <p className={styles.notice}>{t("coach.noKey")}</p>
          ) : (
            <>
              <p className={styles.caption}>{t("coach.intro")}</p>
              {asking ? (
                <div className={styles.confirm} role="group" aria-label={t("coach.create", { cost })}>
                  {t("coach.confirmCreate", { model: s.model, cost })}
                  <div className={styles.actions}>
                    <button type="button" className={styles.primary} disabled={make.isPending} onClick={() => run(false)}>
                      {t("coach.confirmYes")}
                    </button>
                    <button type="button" className={styles.button} disabled={make.isPending} onClick={() => setAsking(false)}>
                      {t("coach.cancel")}
                    </button>
                  </div>
                </div>
              ) : (
                <div className={styles.actions}>
                  <button type="button" className={styles.primary} disabled={make.isPending} onClick={() => setAsking(true)}>
                    {t("coach.create", { cost })}
                  </button>
                </div>
              )}
            </>
          )}
        </>
      );
    } else {
      body = (
        <>
          <CoachReview result={s.result} deaths={deaths} ctx={ctx} />
          {s.available && (
            <details className={styles.regen}>
              <summary>{t("coach.regenerate")}</summary>
              <div className={styles.actions}>
                <label>
                  <input type="checkbox" checked={regenOk} disabled={make.isPending} onChange={(e) => setRegenOk(e.target.checked)} />
                  {t("coach.regenerateConfirm", { cost })}
                </label>
                <button type="button" className={styles.button} disabled={!regenOk || make.isPending} onClick={() => run(true)}>
                  {t("coach.regenerateButton")}
                </button>
              </div>
            </details>
          )}
        </>
      );
    }
  }

  return (
    <div className={styles.coach}>
      {body}
      {make.isPending && (
        <p className={styles.notice} role="status">
          {t("coach.pending", { model: q.data?.model ?? "" })}
        </p>
      )}
      {make.isError && (
        <p className={styles.error} role="alert">
          {coachError(make.error, t)}
        </p>
      )}
    </div>
  );
}
