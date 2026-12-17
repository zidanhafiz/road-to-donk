import { Radar } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router";
import type { Schemas } from "../api/client";
import { type Lang, useAiMutation, useAiSettings, useAiSummary } from "../api/queries";
import { useFormat } from "../i18n/useFormat";
import { CopyGoto } from "../match/CopyGoto";
import { DEFAULT_PLAYER, type Player, replayHref } from "../match/helpers";
import { Loading, Notice } from "../ui";
import { cx, ui } from "../ui/helpers";
import { type AiMode, aiError, aiView, usd } from "./ai";
import { AiHindsight, AiMetaLine, AiWarnings, PaidAction, Regenerate } from "./AiParts";
import s from "./ai.module.css";

type State = Schemas["AiSummaryState"];
type Review = Schemas["MatchReview"];

/**
 * A saved AI review of a match (Phase 9: verdict, 3 points, drills, deaths to rewatch). Model text is plain text
 * (never markup). `replay`: the radar replay address of a death to rewatch (round, tick 5 s before it).
 */
export function AiSummaryResult({ r, replay }: { r: Review; replay?: (round: number, tick: number) => string }) {
  const { t } = useTranslation();
  return (
    <>
      <p className={s.summary}>{r.verdict}</p>
      <h3>{t("aiReview.points")}</h3>
      <ol className={s.points}>
        {r.points.map((p, i) => (
          <li key={i}>
            <span className={cx(s.kind, p.kind === "fix" ? s.fix : s.keep)}>{t(`aiReview.kind.${p.kind}`)}</span> <b>{p.title}</b>
            {p.rounds.length > 0 && <span className={ui.muted}> ({t("aiReview.rounds", { list: [...p.rounds].sort((a, b) => a - b).join(", ") })})</span>}. {p.detail}
          </li>
        ))}
      </ol>
      <h3>{t("aiReview.drills")}</h3>
      <ul>
        {r.drills.map((d, i) => (
          <li key={i}>
            <b>{d.name}</b> <span className={ui.muted}>({t("aiReview.forPoint", { n: d.for_point })})</span>. {d.how}
          </li>
        ))}
      </ul>
      {r.rewatch.length > 0 && (
        <>
          <h3>{t("aiReview.rewatch")}</h3>
          <ul className={s.rewatch}>
            {r.rewatch.map((w, i) => (
              <li key={i}>
                <span>
                  <b>{t("aiReview.roundRef", { round: w.round })}</b>. {w.look_for}
                </span>
                <span className={ui.actions}>
                  {replay && (
                    <Link className={ui.button} to={replay(w.round, w.tick)} title={t("matchReview.radarTitle")}>
                      <Radar size={15} aria-hidden />
                      {t("matchReview.radar")}
                    </Link>
                  )}
                  <CopyGoto tick={w.tick} />
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
      <AiHindsight lines={r.hindsight} />
    </>
  );
}

/** The match summary block for one AI mode and API state (stateless apart from the confirmation step). */
export function AiSummaryView({
  mode,
  state,
  pending,
  error,
  generate,
  replay,
}: {
  mode: AiMode;
  state: State | undefined;
  pending: boolean;
  error?: string | null;
  generate: (force: boolean) => void;
  replay?: (round: number, tick: number) => string;
}) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const view = aiView(mode, "match_summary", state);
  if (view === "off" || view === "locked") return <p className={ui.muted}>{t("aiReview.offHint")}</p>;
  if (!state) return <Loading rows={2} />;
  const cost = usd(state.estimate.usd, fmt);
  return (
    <div className={s.ai}>
      {view === "result" && state.result ? (
        <>
          <AiWarnings meta={state.result} />
          <AiSummaryResult r={state.result.result} replay={replay} />
          <AiMetaLine meta={state.result} />
          {state.available && <Regenerate cost={cost} pending={pending} run={() => generate(true)} />}
        </>
      ) : view === "noKey" ? (
        <Notice tone="warning">
          <p>{t("aiReview.noKey")}</p>
        </Notice>
      ) : (
        <>
          <p className={ui.muted}>{t("aiReview.summaryIntro")}</p>
          <PaidAction
            label={t("aiReview.generateSummary", { cost })}
            confirmText={t("aiReview.confirmSummary", { model: state.model, cost, tokens: fmt.number(state.estimate.input_tokens) })}
            pending={pending}
            run={() => generate(false)}
          />
        </>
      )}
      {pending && (
        <Notice role="status">
          <p>{t("aiReview.pending", { model: state.model })}</p>
        </Notice>
      )}
      {error && (
        <Notice tone="error" role="alert">
          <p>{error}</p>
        </Notice>
      )}
    </div>
  );
}

/** "AI review" of a match: shown and paid for only in an AI mode that allows it, after a confirmation. */
export function AiSummary({ demoId, player }: { demoId: string; player?: Player }) {
  const { t, i18n } = useTranslation();
  const [search] = useSearchParams();
  const lang: Lang = i18n.language === "id" ? "id" : "en";
  const settings = useAiSettings();
  const mode = settings.data?.mode ?? "off";
  const q = useAiSummary(mode !== "off" ? demoId : undefined, lang, player);
  const make = useAiMutation(demoId, lang, player);
  if (settings.isPending) return <Loading rows={1} />;
  if (q.isError) return <p role="alert">{t("common.error", { message: q.error.message })}</p>;
  return (
    <AiSummaryView
      mode={mode}
      state={q.data}
      pending={make.isPending}
      error={make.isError ? aiError(make.error, t) : null}
      generate={(force) => make.mutate({ force })}
      replay={(round, tick) => replayHref(demoId, round, tick, player ?? DEFAULT_PLAYER, search.get("lang"))}
    />
  );
}
