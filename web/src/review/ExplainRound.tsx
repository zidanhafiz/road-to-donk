import { useTranslation } from "react-i18next";
import type { Schemas } from "../api/client";
import { type Lang, useAiMutation, useAiRound, useAiSettings, useRoundReview } from "../api/queries";
import { useFormat } from "../i18n/useFormat";
import type { Player } from "../match/helpers";
import { Loading, Notice } from "../ui";
import { ui } from "../ui/helpers";
import { type AiMode, aiError, aiView, usd } from "./ai";
import { AiHindsight, AiMetaLine, AiWarnings, PaidAction, Regenerate } from "./AiParts";
import s from "./ai.module.css";
import { mmss } from "./model";

type State = Schemas["AiRoundState"];
type Explanation = Schemas["RoundExplanation"];
/** What the page knows of a moment, to name it by time and type instead of its idx. */
export interface MomentRef {
  idx: number;
  clock_s: number | null;
  type: string;
}

/** A saved round explanation. Model text is plain text (never markup). */
export function ExplainRoundResult({ r, moments }: { r: Explanation; moments?: readonly MomentRef[] }) {
  const { t } = useTranslation();
  const byIdx = new Map((moments ?? []).map((m) => [m.idx, m]));
  return (
    <>
      <p className={s.summary}>{r.summary}</p>
      {r.moments.length > 0 && (
        <ul>
          {r.moments.map((m) => {
            const ref = byIdx.get(m.idx);
            return (
              <li key={m.idx}>
                {ref && <b>{t("aiReview.momentAt", { time: mmss(ref.clock_s), type: t(`gameReview.type.${ref.type}`, { defaultValue: ref.type }) })}. </b>}
                {m.explanation}
              </li>
            );
          })}
        </ul>
      )}
      <p>
        <b>{t("aiReview.takeaway")}:</b> {r.takeaway}
      </p>
      <AiHindsight lines={r.hindsight} />
    </>
  );
}

/** "Explain this round" for one AI mode and API state (stateless apart from the confirmation step). */
export function ExplainRoundView({
  mode,
  round,
  state,
  moments,
  pending,
  error,
  generate,
}: {
  mode: AiMode;
  round: number;
  state: State | undefined;
  moments?: readonly MomentRef[];
  pending: boolean;
  error?: string | null;
  generate: (force: boolean) => void;
}) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const view = aiView(mode, "round_on_demand", state);
  if (view === "off") return <p className={ui.caption}>{t("aiReview.roundOffHint")}</p>;
  if (view === "locked") return <p className={ui.caption}>{t("aiReview.roundLocked")}</p>;
  if (!state) return <Loading rows={1} />;
  const cost = usd(state.estimate.usd, fmt);
  return (
    <div className={s.ai}>
      {view === "result" && state.result ? (
        <>
          <AiWarnings meta={state.result} />
          <ExplainRoundResult r={state.result.result} moments={moments} />
          <AiMetaLine meta={state.result} />
          {state.available && <Regenerate cost={cost} pending={pending} run={() => generate(true)} />}
        </>
      ) : view === "noKey" ? (
        <Notice tone="warning">
          <p>{t("aiReview.noKey")}</p>
        </Notice>
      ) : (
        <PaidAction
          label={t("aiReview.explainRound", { cost })}
          confirmText={t("aiReview.confirmRound", { model: state.model, round, cost, tokens: fmt.number(state.estimate.input_tokens) })}
          pending={pending}
          run={() => generate(false)}
        />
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

/**
 * Self-contained "Explain this round" (Phase 7 G8): mount it anywhere a demo and a round are known
 * (Review match page, the replay). It reads the AI setting itself: with the AI off it shows only a
 * hint; a cached explanation shows without a new call; a new one is a PAID call, made only after the
 * confirmation that shows the estimated cost. Key it by demo, round and language, so a pending call
 * stays with its round.
 */
export function ExplainRound({ demoId, round, player }: { demoId: string; round: number; player?: Player }) {
  const { t, i18n } = useTranslation();
  const lang: Lang = i18n.language === "id" ? "id" : "en";
  const settings = useAiSettings();
  const mode = settings.data?.mode ?? "off";
  const on = mode === "round_on_demand";
  const q = useAiRound(on ? demoId : undefined, round, lang, player);
  const review = useRoundReview(on && q.data?.result ? demoId : undefined, round, player);
  const make = useAiMutation(demoId, lang, player, round);
  if (settings.isPending) return <Loading rows={1} />;
  if (q.isError) return <p role="alert">{t("common.error", { message: q.error.message })}</p>;
  return (
    <ExplainRoundView
      mode={mode}
      round={round}
      state={q.data}
      moments={review.data?.moments}
      pending={make.isPending}
      error={make.isError ? aiError(make.error, t) : null}
      generate={(force) => make.mutate({ force })}
    />
  );
}
