import { memo, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { translated } from "../i18n/deathNote";
import { cx } from "../ui/helpers";
import {
  type EvalStep,
  LABEL_STYLE,
  type Moment,
  displayPct,
  leftPct,
  markedSteps,
  mmss,
  momentJump,
  stepArea,
  stepIndex,
  stepPath,
} from "./model";
import s from "./review.module.css";
import { stepTip } from "./text";

const EvalChart = memo(function EvalChart({ steps, t0, t1 }: { steps: EvalStep[]; t0: number; t1: number }) {
  const line = useMemo(() => stepPath(steps, t0, t1), [steps, t0, t1]);
  const area = useMemo(() => stepArea(steps, t0, t1), [steps, t0, t1]);
  return (
    <svg className={s.evalSvg} viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden>
      <defs>
        <clipPath id="eval-above">
          <rect x="0" y="0" width="100" height="50" />
        </clipPath>
        <clipPath id="eval-below">
          <rect x="0" y="50" width="100" height="50" />
        </clipPath>
      </defs>
      <path d={area} className={s.areaAhead} clipPath="url(#eval-above)" />
      <path d={area} className={s.areaBehind} clipPath="url(#eval-below)" />
      <line x1="0" x2="100" y1="50" y2="50" className={s.midline} vectorEffect="non-scaling-stroke" />
      <path d={line} className={s.evalLine} vectorEffect="non-scaling-stroke" />
    </svg>
  );
});

/**
 * Eval bar: the player's team win chance over the round as a step chart on the same time axis as
 * the timeline above it, with the playback position, kill / plant / round-end steps, and the
 * player's moments as label markers. Hover shows the step in force (rounded to 5 %, cell n);
 * a click seeks there, a moment marker jumps to a few seconds before the moment.
 */
export function EvalBar({
  steps,
  moments,
  t0,
  t1,
  tick,
  tickRate,
  onSeek,
}: {
  steps: EvalStep[];
  moments: Moment[];
  t0: number;
  t1: number;
  tick: number;
  tickRate: number;
  onSeek: (tick: number) => void;
}) {
  const { t } = useTranslation();
  const [hover, setHover] = useState<number | null>(null);
  const marks = useMemo(() => markedSteps(steps), [steps]);
  const tickAt = (e: React.MouseEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const f = r.width > 0 ? Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) : 0;
    return t0 + f * (t1 - t0);
  };
  const hoverStep = hover != null ? steps[stepIndex(steps, hover)] : null;
  return (
    <div className={s.evalBar}>
      <div
        className={s.evalChart}
        role="img"
        aria-label={t("gameReview.evalAria")}
        onMouseMove={(e) => setHover(tickAt(e))}
        onMouseLeave={() => setHover(null)}
        onClick={(e) => onSeek(tickAt(e))}
      >
        <EvalChart steps={steps} t0={t0} t1={t1} />
        {marks.map((m, i) => (
          <span
            key={`${m.tick}-${i}`}
            className={cx(s.stepDot, s[`ev_${m.event}`])}
            style={{ left: `${leftPct(m.tick, t0, t1)}%`, top: `${100 - displayPct(m.wp)}%` }}
            aria-hidden
          />
        ))}
        <span className={s.cursor} style={{ left: `${leftPct(tick, t0, t1)}%` }} aria-hidden />
        {hoverStep && hover != null && (
          <span className={s.tip} style={{ left: `${leftPct(hover, t0, t1)}%` }} role="status">
            {stepTip(t, hoverStep)}
          </span>
        )}
      </div>
      <div className={s.momentTrack}>
        {moments.map((m) => {
          const label = translated(t, `gameReview.label.${m.label}`, m.label);
          const title = t("gameReview.markTitle", {
            time: mmss(m.clock_s),
            label: m.evaluated ? label : t("gameReview.notJudged"),
            type: translated(t, `gameReview.type.${m.type}`, m.type),
          });
          return (
            <button
              key={m.idx}
              type="button"
              className={cx(s.momentMark, !m.evaluated && s.quiet)}
              style={{ left: `${leftPct(m.tick, t0, t1)}%`, ...(m.evaluated ? { color: LABEL_STYLE[m.label].color } : {}) }}
              title={title}
              aria-label={title}
              onClick={() => onSeek(momentJump(m, t0, tickRate))}
            >
              {m.evaluated ? LABEL_STYLE[m.label].glyph : "·"}
            </button>
          );
        })}
      </div>
    </div>
  );
}
