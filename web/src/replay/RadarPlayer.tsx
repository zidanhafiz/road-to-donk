import { Activity, Check, Copy, Eye, EyeOff, FastForward, Flag, GraduationCap, ListChecks, Pause, Play, Rewind } from "lucide-react";
import { memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { translated } from "../i18n/deathNote";
import { useFormat } from "../i18n/useFormat";
import { CoachCard } from "../review/CoachCard";
import { COACH_SLOW_SPEED, coachSpeed, coachStops, nextStop, passedStop, prevStop } from "../review/coach";
import { EvalBar } from "../review/EvalBar";
import { type ReviewOptions, type RoundReview, activeMoment, displayPct, momentJump, stepIndex } from "../review/model";
import { MomentsPanel } from "../review/MomentsPanel";
import reviewStyles from "../review/review.module.css";
import { RoundCard } from "../review/RoundCard";
import { cx } from "../ui/helpers";
import { canvasSize, drawFrame } from "./draw";
import { type Mark, type Replay, clampTick, clock, jumpBefore, timelineMarks } from "./engine";
import { useCanvasText, useRadarImages } from "./hooks";
import { type PreaimProps, drawPreaim } from "./preaim"; // G6 pre-aim layer
import { PreaimToggle } from "./PreaimToggle";
import styles from "./RadarPlayer.module.css";

const SPEEDS = [0.25, 0.5, 1, 2, 4];
/** Longest step of one animation frame: after a hidden tab the replay resumes instead of leaping. */
const MAX_FRAME_MS = 100;

/** Smallest height the radar is shrunk to on short screens (the page scrolls below that). */
const MIN_CANVAS_PX = 360;
const BOTTOM_GAP_PX = 12;

/**
 * Fit the canvas into the window below wherever it starts on the page (pickers, notes and controls
 * above it vary), so the whole radar is visible at 1080p without scrolling. Re-measured when the
 * window or the page layout changes size.
 */
function useFitToWindow(ref: React.RefObject<HTMLCanvasElement | null>) {
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const fit = () => {
      const top = el.getBoundingClientRect().top + window.scrollY;
      const h = `${Math.max(MIN_CANVAS_PX, Math.floor(window.innerHeight - top - BOTTOM_GAP_PX))}px`;
      if (el.style.maxHeight !== h) el.style.maxHeight = h;
    };
    fit();
    const ro = new ResizeObserver(fit);
    ro.observe(document.body);
    window.addEventListener("resize", fit);
    return () => {
      ro.disconnect();
      window.removeEventListener("resize", fit);
    };
  }, [ref]);
}

/** Keys typed into a form control belong to it, not to the player. */
function isFormControl(el: EventTarget | null): boolean {
  return el instanceof HTMLInputElement || el instanceof HTMLSelectElement || el instanceof HTMLTextAreaElement;
}

const Timeline = memo(function Timeline({
  P,
  tick,
  onSeek,
}: {
  P: Replay;
  tick: number;
  onSeek: (t: number) => void;
}) {
  const { t } = useTranslation();
  const marks = useMemo(() => timelineMarks(P), [P]);
  const title = (m: Mark) => {
    if (m.kind === "sync" || !m.kill) return t("replay.syncTitle");
    const k = m.kill;
    const base = t("replay.markKill", { attacker: k.a || t("replay.world"), victim: k.v, weapon: k.w });
    const tags = (m.tags ?? []).map((tag) => translated(t, `tag.${tag}.label`, tag));
    return tags.length ? `${base} · ${tags.join(", ")}` : base;
  };
  return (
    <div className={styles.timeline}>
      <input
        type="range"
        aria-label={t("replay.timeline")}
        min={P.t0}
        max={P.t1}
        step={1}
        value={Math.round(tick)}
        onChange={(e) => onSeek(Number(e.target.value))}
      />
      {marks.map((m, i) => (
        <button
          key={`${m.kind}-${m.tick}-${i}`}
          type="button"
          className={`${styles.mark} ${m.kind === "other" ? "" : styles[m.kind]}`}
          style={{ left: `${m.left}%` }}
          title={title(m)}
          aria-label={title(m)}
          onClick={() => onSeek(jumpBefore(P, m.tick))}
        />
      ))}
    </div>
  );
});

/**
 * Game Review toggles in the toolbar: eval bar, moments panel, fog of war, coaching mode (URL options of
 * the page) and the round card (opened and closed here; ?card=0 only stops it opening by itself).
 */
function ReviewToggles({
  options,
  hasFog,
  onOptions,
  cardOpen,
  onCard,
}: {
  options: ReviewOptions;
  hasFog: boolean;
  onOptions: (p: Partial<ReviewOptions>) => void;
  cardOpen: boolean;
  /** undefined while there is no review to show */
  onCard?: () => void;
}) {
  const { t } = useTranslation();
  const fmt = useFormat();
  return (
    <>
      <button
        type="button"
        className={styles.toggle}
        aria-pressed={options.coach}
        title={t("gameReview.coachTitle", { speed: fmt.number(COACH_SLOW_SPEED, 1) })}
        onClick={() => onOptions({ coach: !options.coach })}
      >
        <GraduationCap size={15} aria-hidden />
        {t("gameReview.coach")}
      </button>
      <button
        type="button"
        className={styles.toggle}
        aria-pressed={cardOpen}
        disabled={!onCard}
        title={t("gameReview.roundCardTitle")}
        onClick={onCard}
      >
        <Flag size={15} aria-hidden />
        {t("gameReview.roundCard")}
      </button>
      <button
        type="button"
        className={styles.toggle}
        aria-pressed={options.evalBar}
        title={t("gameReview.evalBarTitle")}
        onClick={() => onOptions({ evalBar: !options.evalBar })}
      >
        <Activity size={15} aria-hidden />
        {t("gameReview.evalBar")}
      </button>
      <button
        type="button"
        className={styles.toggle}
        aria-pressed={options.moments}
        title={t("gameReview.momentsTitle")}
        onClick={() => onOptions({ moments: !options.moments })}
      >
        <ListChecks size={15} aria-hidden />
        {t("gameReview.moments")}
      </button>
      <span className={styles.pair} role="radiogroup" aria-label={t("gameReview.fog")} title={hasFog ? undefined : t("gameReview.fogUnavailable")}>
        {(["reality", "view"] as const).map((f) => (
          <button
            key={f}
            type="button"
            role="radio"
            className={styles.toggle}
            aria-checked={hasFog && options.fog === f}
            disabled={!hasFog}
            title={hasFog ? t(f === "view" ? "gameReview.fogViewTitle" : "gameReview.fogRealityTitle") : t("gameReview.fogUnavailable")}
            onClick={() => onOptions({ fog: f })}
          >
            {f === "view" ? <EyeOff size={15} aria-hidden /> : <Eye size={15} aria-hidden />}
            {t(f === "view" ? "gameReview.fogView" : "gameReview.fogReality")}
          </button>
        ))}
      </span>
    </>
  );
}

/**
 * Radar replay of one round: canvas, controls, timeline. Names from demos are only ever text.
 * With `review` (Phase 7 G10): eval bar under the timeline, moments beside the radar, fog of war,
 * the round card, and coaching mode (slow down before the moments worth a look, stop at each with a
 * coaching card); `options` say what is shown and `onOptions` changes them (the page keeps them in the
 * URL). `onNextRound` moves to the next round (coaching card, R key); undefined in the last round.
 */
export function RadarPlayer({
  replay: P,
  review: reviewProp,
  options,
  onOptions,
  onNextRound,
  preaim,
}: {
  replay: Replay;
  review?: RoundReview | null;
  options?: ReviewOptions;
  onOptions?: (patch: Partial<ReviewOptions>) => void;
  onNextRound?: () => void;
  /** G6 pre-aim layer and its toggle (see preaim.ts) */
  preaim?: PreaimProps;
}) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const cur = useRef(P.start);
  const { radars, loaded } = useRadarImages(P.map, P.has_lower);
  const [tick, setTick] = useState(P.start);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [copied, setCopied] = useState(false);
  useFitToWindow(canvasRef);

  const text = useCanvasText();
  const fog = options && P.fog ? options.fog : undefined;
  // a review of another round (still loading the new one) is not shown
  const review = reviewProp && reviewProp.round === P.round ? reviewProp : null;
  const coach = !!options?.coach && !!review;
  const stops = useMemo(() => (coach && review ? coachStops(review.moments, P.t0, P.tick_rate) : []), [coach, review, P.t0, P.tick_rate]);
  /** index in `stops` playback is at (paused on, jumped to, played on from); null after a manual seek */
  const [at, setAt] = useState<number | null>(null);
  /** index in `stops` whose coaching card is open (playback stopped there) */
  const [stopped, setStopped] = useState<number | null>(null);
  const [cardOpen, setCardOpen] = useState(() => !!options?.roundCard);

  const redraw = useCallback(() => {
    const ctx = canvasRef.current?.getContext("2d");
    if (ctx) drawFrame(ctx, P, cur.current, radars.current, text, { fog });
    if (ctx) drawPreaim(ctx, P, cur.current, preaim?.layer);
  }, [P, radars, text, fog, preaim?.layer]);

  const moveTo = useCallback(
    (to: number) => {
      cur.current = clampTick(P, to);
      setTick(cur.current);
      redraw();
    },
    [P, redraw],
  );
  /** A seek by the user (timeline, arrows, moments, eval bar): coaching navigation goes by position again. */
  const seek = useCallback(
    (to: number) => {
      setAt(null);
      moveTo(to);
    },
    [moveTo],
  );

  // A new round: back to its start, paused
  useEffect(() => {
    cur.current = clampTick(P, P.start);
    setTick(cur.current);
    setPlaying(false);
  }, [P]);

  // A new round (not a new ghost in the same round): the round card opens unless ?card=0, coaching
  // restarts (state adjusted while rendering, React's pattern for state that follows a prop)
  const roundKey = `${P.map}:${P.round}:${P.t0}`;
  const [shownRound, setShownRound] = useState(roundKey);
  if (shownRound !== roundKey) {
    setShownRound(roundKey);
    setCardOpen(!!options?.roundCard);
    setAt(null);
    setStopped(null);
  }

  /** Start playback: the cards make way. */
  const play = useCallback(() => {
    setStopped(null);
    setCardOpen(false);
    setPlaying(true);
  }, []);

  /** Coaching: jump to a few seconds before stop i and play into it (it slows down and stops there). */
  const goStop = useCallback(
    (i: number | null) => {
      if (i == null || !stops[i]) return;
      const st = stops[i];
      setAt(i);
      setCardOpen(false);
      if (st.jump >= st.tick || (i > 0 && stops[i - 1].tick === st.tick)) {
        // no lead-up to play (a moment at the round start), or playing into it would stop at the
        // earlier stop of the same tick: stop right there
        moveTo(st.tick);
        setPlaying(false);
        setStopped(i);
      } else {
        moveTo(st.jump);
        play();
      }
    },
    [stops, moveTo, play],
  );
  const goNext = useCallback(() => goStop(nextStop(stops, cur.current, at)), [goStop, stops, at]);
  const goPrev = useCallback(() => goStop(prevStop(stops, cur.current, at)), [goStop, stops, at]);

  // Redraw on a new round and whenever a radar image (served and cached by the API) has loaded
  useEffect(redraw, [redraw, loaded]);

  // Animation loop, only while playing. Coaching: slower in a stop's lead-up, and a stop pauses playback.
  useEffect(() => {
    if (!playing) return;
    let last: number | null = null;
    let id = requestAnimationFrame(function step(ts) {
      if (last !== null) {
        const from = cur.current;
        let to = from + (Math.min(ts - last, MAX_FRAME_MS) / 1000) * P.tick_rate * coachSpeed(stops, from, speed);
        const hit = passedStop(stops, from, to);
        if (hit) {
          to = hit.tick;
          const i = stops.indexOf(hit);
          setPlaying(false);
          setAt(i);
          setStopped(i);
        }
        cur.current = to;
      }
      last = ts;
      if (cur.current >= P.t1) {
        cur.current = P.t1;
        setPlaying(false);
      }
      setTick(cur.current);
      redraw();
      id = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(id);
  }, [playing, speed, P, redraw, stops]);

  const togglePlay = useCallback(() => {
    if (playing) {
      setPlaying(false);
      return;
    }
    if (cur.current >= P.t1) cur.current = P.t0;
    play();
  }, [P, playing, play]);

  // Keyboard: space = play/pause, arrows = 5 seconds, Esc = close the cards; coaching: N / P = next /
  // previous moment, R = next round
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (isFormControl(e.target) || e.altKey || e.ctrlKey || e.metaKey) return;
      if (e.code === "Space") {
        // always play/pause, also with a control button or timeline marker focused (after a click):
        // preventDefault stops that button's own space click; Enter still activates it
        e.preventDefault();
        togglePlay();
      } else if (e.code === "ArrowLeft") {
        seek(cur.current - 5 * P.tick_rate);
      } else if (e.code === "ArrowRight") {
        seek(cur.current + 5 * P.tick_rate);
      } else if (e.code === "Escape") {
        setCardOpen(false);
        setStopped(null);
      } else if (coach && e.code === "KeyN") {
        goNext();
      } else if (coach && e.code === "KeyP") {
        goPrev();
      } else if (coach && e.code === "KeyR" && onNextRound) {
        onNextRound();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [P, seek, togglePlay, coach, goNext, goPrev, onNextRound]);

  const goto = `demo_gototick ${Math.round(tick)}`;
  const copy = () => {
    void navigator.clipboard?.writeText(goto).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    });
  };
  const c = clock(P, tick);
  const size = canvasSize(P);
  const G = P.ghost;
  const steps = review?.steps ?? [];
  const showEval = !!options?.evalBar && steps.length > 0;
  const showMoments = !!options?.moments && !!review;
  const moments = review?.moments ?? [];
  const active = showMoments ? activeMoment(moments, tick, P.t0, P.tick_rate) : null;
  const stopMoment = stopped != null && stops[stopped] ? moments.find((m) => m.idx === stops[stopped].idx) : undefined;
  const decisive = review?.decisive_idx != null ? moments.find((m) => m.idx === review.decisive_idx) : undefined;
  const showCard = !stopMoment && cardOpen && !!review;
  const slowed = coach && playing && coachSpeed(stops, tick, speed) < speed;
  const side = showMoments || !!stopMoment || showCard || coach;

  return (
    <div>
      <div className={styles.bar}>
        <button type="button" title={t("replay.backTitle")} onClick={() => seek(cur.current - 5 * P.tick_rate)}>
          <Rewind size={15} aria-hidden />
          {t("replay.back")}
        </button>
        <button type="button" className={styles.playBtn} title={t("replay.playTitle")} onClick={togglePlay}>
          {playing ? <Pause size={16} aria-hidden /> : <Play size={16} aria-hidden />}
          {playing ? t("replay.pause") : t("replay.play")}
        </button>
        <button type="button" title={t("replay.forwardTitle")} onClick={() => seek(cur.current + 5 * P.tick_rate)}>
          {t("replay.forward")}
          <FastForward size={15} aria-hidden />
        </button>
        <select aria-label={t("replay.speed")} title={t("replay.speed")} value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>
          {SPEEDS.map((s) => (
            <option key={s} value={s}>
              {fmt.number(s, s < 1 ? 2 : 0)}×
            </option>
          ))}
        </select>
        {options && onOptions && (
          <ReviewToggles
            options={options}
            hasFog={!!P.fog}
            onOptions={onOptions}
            cardOpen={showCard}
            onCard={
              review
                ? () => {
                    // the round card takes the coaching card's place
                    setStopped(null);
                    setCardOpen(!showCard);
                  }
                : undefined
            }
          />
        )}
        {preaim && <PreaimToggle {...preaim} />}
        <div className={styles.hud}>
          <span>
            {t("replay.round")} <b>{P.round}</b>
          </span>
          {showEval && (
            <span>
              {t("gameReview.winChance")} <b>{displayPct(steps[stepIndex(steps, tick)].wp)}%</b>
            </span>
          )}
          <span>
            {t("replay.time")} <b>{c.text}</b> {c.ended && t("replay.ended")}
          </span>
          {slowed && <span className={styles.slow}>{t("gameReview.coachSlow", { speed: fmt.number(COACH_SLOW_SPEED, 1) })}</span>}
          <button type="button" className={styles.goto} title={t("replay.copyTitle")} onClick={copy}>
            {copied ? <Check size={14} aria-hidden /> : <Copy size={14} aria-hidden />}
            {goto}
            {copied && ` ${t("replay.copied")}`}
          </button>
        </div>
      </div>
      <Timeline P={P} tick={tick} onSeek={seek} />
      {showEval && <EvalBar steps={steps} moments={moments} t0={P.t0} t1={P.t1} tick={tick} tickRate={P.tick_rate} onSeek={seek} />}
      <div className={cx(side && reviewStyles.stage)}>
        <canvas ref={canvasRef} className={styles.canvas} width={size.width} height={size.height} />
        {side && (
          <div className={reviewStyles.side}>
            {stopMoment ? (
              <CoachCard
                moment={stopMoment}
                n={stopped! + 1}
                total={stops.length}
                nav={{
                  onContinue: play,
                  onPrev: prevStop(stops, tick, at) != null ? goPrev : undefined,
                  onNext: nextStop(stops, tick, at) != null ? goNext : undefined,
                  onNextRound,
                  onClose: () => setStopped(null),
                }}
              />
            ) : showCard && review ? (
              <RoundCard
                review={review}
                onClose={() => setCardOpen(false)}
                onPlay={play}
                onWatchDecisive={
                  decisive
                    ? () => {
                        seek(momentJump(decisive, P.t0, P.tick_rate));
                        play();
                      }
                    : undefined
                }
              />
            ) : null}
            {coach && !stops.length && <p className={reviewStyles.note}>{t("gameReview.coachNoStops")}</p>}
            {showMoments && (
              <MomentsPanel
                key={roundKey}
                moments={moments}
                decisiveIdx={review?.decisive_idx ?? null}
                activeIdx={active}
                t0={P.t0}
                tickRate={P.tick_rate}
                onSeek={seek}
              />
            )}
          </div>
        )}
      </div>
      <div className={styles.legend}>
        <span>
          <span className={styles.dot} style={{ background: "var(--c-ct)" }} />
          CT
        </span>
        <span>
          <span className={styles.dot} style={{ background: "var(--c-t)" }} />T
        </span>
        <span>
          <span className={styles.dot} style={{ background: "transparent", border: "2px solid #fff" }} />
          {t("replay.legendYou")}
        </span>
        <span>{t("replay.legendMarks")}</span>
        <span>{t("replay.legendTimeline")}</span>
        {G && (
          <span>
            <span className={styles.dot} style={{ background: "var(--c-ghost)" }} />
            {t("replay.legendGhost")}
          </span>
        )}
        {fog === "reality" && <span>{t("gameReview.legendReality")}</span>}
        {fog === "view" && <span>{t("gameReview.legendView", { s: fmt.number(P.fog?.memory_s ?? 0, 0) })}</span>}
      </div>
      {G && (
        <div className={styles.legend}>
          {t("replay.ghostInfo", {
            who: translated(t, `group.donk ${G.source === "pro" ? "pro" : "FACEIT"}`, G.source),
            demo: G.demo_id,
            round: G.round,
            outcome: translated(t, `duel.${G.outcome}`, G.outcome),
            distance: fmt.number(G.distance, 2),
          })}
        </div>
      )}
    </div>
  );
}
