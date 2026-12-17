import { EyeOff, Sparkles } from "lucide-react";
import { type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";
import type { Schemas } from "../api/client";
import { useFormat } from "../i18n/useFormat";
import { dateTime } from "../match/helpers";
import { Notice } from "../ui";
import { ui } from "../ui/helpers";
import { hindsightLine, type PaidEvent, type PaidStep, paidStep } from "./ai";
import rs from "./ReviewText.module.css";
import s from "./ai.module.css";

type Meta = Schemas["AiSummaryResult"] | Schemas["AiRoundResult"];

/**
 * The paid button and its confirmation, without state (so it can be rendered in any step). Nothing is
 * sent until the second, explicit "Yes" in the confirmation, which repeats the model and the cost.
 */
export function PaidActionView({
  label,
  confirmText,
  asking,
  pending,
  onAsk,
  onConfirm,
  onCancel,
}: {
  label: string;
  confirmText: string;
  asking: boolean;
  pending: boolean;
  onAsk: () => void;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const { t } = useTranslation();
  if (!asking) {
    return (
      <div className={ui.actions}>
        <button type="button" className={ui.primary} disabled={pending} onClick={onAsk}>
          <Sparkles size={15} aria-hidden />
          {label}
        </button>
      </div>
    );
  }
  return (
    <Notice tone="warning">
      <div className={s.confirm} role="group" aria-label={label}>
        {confirmText}
        <div className={ui.actions}>
          <button type="button" className={ui.primary} disabled={pending} onClick={onConfirm}>
            {t("aiReview.confirmYes")}
          </button>
          <button type="button" className={ui.button} disabled={pending} onClick={onCancel}>
            {t("aiReview.cancel")}
          </button>
        </div>
      </div>
    </Notice>
  );
}

/** PaidActionView with its "asking" step; `run` is called only from the confirmation. */
export function PaidAction({ label, confirmText, pending, run }: { label: string; confirmText: string; pending: boolean; run: () => void }) {
  const [step, setStep] = useState<PaidStep>("idle");
  const on = (event: PaidEvent) => {
    const next = paidStep(step, event);
    setStep(next.step);
    if (next.run) run();
  };
  return (
    <PaidActionView
      label={label}
      confirmText={confirmText}
      asking={step === "asking"}
      pending={pending}
      onAsk={() => on("ask")}
      onCancel={() => on("cancel")}
      onConfirm={() => on("confirm")}
    />
  );
}

/** Regenerate a cached result: a paid call again, behind a checkbox. */
export function Regenerate({ cost, pending, run }: { cost: string; pending: boolean; run: () => void }) {
  const { t } = useTranslation();
  const [ok, setOk] = useState(false);
  return (
    <details className={s.regen}>
      <summary>{t("aiReview.regenerate")}</summary>
      <div className={ui.actions}>
        <label>
          <input type="checkbox" checked={ok} disabled={pending} onChange={(e) => setOk(e.target.checked)} />
          {t("aiReview.regenerateConfirm", { cost })}
        </label>
        <button
          type="button"
          className={ui.button}
          disabled={!ok || pending}
          onClick={() => {
            setOk(false);
            run();
          }}
        >
          {t("aiReview.regenerateButton")}
        </button>
      </div>
    </details>
  );
}

/** Lines the model wrote from the hindsight part only: set apart like the template hindsight lines. */
export function AiHindsight({ lines }: { lines: string[] }) {
  const { t } = useTranslation();
  if (!lines.length) return null;
  return (
    <aside className={rs.hindsight} aria-label={t("aiReview.hindsight")}>
      <p className={rs.hindsightHead}>
        <EyeOff size={14} aria-hidden />
        <span>{t("aiReview.hindsight")}</span>
        <span className={rs.hindsightHint}>{t("aiReview.hindsightHint")}</span>
      </p>
      <ul className={rs.lines}>
        {lines.map((l, i) => (
          <li key={i}>{hindsightLine(l)}</li>
        ))}
      </ul>
    </aside>
  );
}

/** Warnings (stale, failed check) above a result. */
export function AiWarnings({ meta }: { meta: Meta }) {
  const { t } = useTranslation();
  return (
    <>
      {meta.stale && (
        <Notice>
          <p>{t("aiReview.stale")}</p>
        </Notice>
      )}
      {!meta.passed && (
        <Notice tone="warning" role="alert">
          <p>{t("aiReview.notPassed")}</p>
          <ul>
            {meta.problems.map((p, i) => (
              <li key={i}>{p}</li>
            ))}
          </ul>
        </Notice>
      )}
    </>
  );
}

/** How a result was made: model, attempts, tokens, date. */
export function AiMetaLine({ meta }: { meta: Meta }) {
  const { t } = useTranslation();
  const fmt = useFormat();
  return (
    <p className={ui.caption}>
      {t("aiReview.meta", {
        model: meta.model,
        fallback: meta.fallback_models.length ? t("aiReview.fallback", { models: meta.fallback_models.join(", ") }) : "",
        via: t(meta.via === "batch" ? "aiReview.viaBatch" : "aiReview.viaDirect"),
        attempts: fmt.number(meta.attempts),
        tokensIn: fmt.number(meta.input_tokens),
        tokensOut: fmt.number(meta.output_tokens),
        date: dateTime(meta.created_at, fmt),
      })}{" "}
      {t("aiReview.checked")}
    </p>
  );
}

export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <>
      <h3>{title}</h3>
      {children}
    </>
  );
}
