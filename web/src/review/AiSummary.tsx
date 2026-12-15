import { useTranslation } from "react-i18next";
import type { Schemas } from "../api/client";
import { type Lang, useAiMutation, useAiSettings, useAiSummary } from "../api/queries";
import { useFormat } from "../i18n/useFormat";
import { type Player, paragraphs } from "../match/helpers";
import { Loading, Notice } from "../ui";
import { ui } from "../ui/helpers";
import { type AiMode, aiError, aiView, usd } from "./ai";
import { AiHindsight, AiMetaLine, AiWarnings, PaidAction, Regenerate } from "./AiParts";
import s from "./ai.module.css";

type State = Schemas["AiSummaryState"];
type Summary = Schemas["MatchSummary"];

/** A saved match summary. Model text is plain text (never markup). */
export function AiSummaryResult({ r }: { r: Summary }) {
  const { t } = useTranslation();
  return (
    <>
      {paragraphs(r.summary).map((p, i) => (
        <p key={i} className={s.summary}>
          {p}
        </p>
      ))}
      <h3>{t("aiReview.keyRounds")}</h3>
      <ul>
        {r.key_rounds.map((k, i) => (
          <li key={i}>
            <b>{t("aiReview.roundRef", { round: k.round })}</b>. {k.why}
          </li>
        ))}
      </ul>
      <h3>{t("aiReview.patterns")}</h3>
      <ol>
        {r.patterns.map((p, i) => (
          <li key={i}>
            <b>{p.title}</b>
            {p.rounds.length > 0 && ` (${t("aiReview.rounds", { list: p.rounds.join(", ") })})`}. {p.explanation}
          </li>
        ))}
      </ol>
      <h3>{t("aiReview.focus")}</h3>
      <ul>
        {r.focus.map((f, i) => (
          <li key={i}>{f}</li>
        ))}
      </ul>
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
}: {
  mode: AiMode;
  state: State | undefined;
  pending: boolean;
  error?: string | null;
  generate: (force: boolean) => void;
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
          <AiSummaryResult r={state.result.result} />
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

/** "AI match summary": shown and paid for only in an AI mode that allows it, after a confirmation. */
export function AiSummary({ demoId, player }: { demoId: string; player?: Player }) {
  const { t, i18n } = useTranslation();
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
    />
  );
}
