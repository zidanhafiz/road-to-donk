import { Check, Copy, Pause, Play, Rewind, FastForward } from "lucide-react";
import { memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { translated } from "../i18n/deathNote";
import { useFormat } from "../i18n/useFormat";
import { canvasSize, drawFrame } from "./draw";
import { type Mark, type Replay, clampTick, clock, jumpBefore, timelineMarks } from "./engine";
import { useCanvasText, useRadarImages } from "./hooks";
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

/** Radar replay of one round: canvas, controls, timeline. Names from demos are only ever text. */
export function RadarPlayer({ replay: P }: { replay: Replay }) {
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

  const redraw = useCallback(() => {
    const ctx = canvasRef.current?.getContext("2d");
    if (ctx) drawFrame(ctx, P, cur.current, radars.current, text);
  }, [P, radars, text]);

  const seek = useCallback(
    (to: number) => {
      cur.current = clampTick(P, to);
      setTick(cur.current);
      redraw();
    },
    [P, redraw],
  );

  // A new round: back to its start, paused
  useEffect(() => {
    cur.current = clampTick(P, P.start);
    setTick(cur.current);
    setPlaying(false);
  }, [P]);

  // Redraw on a new round and whenever a radar image (served and cached by the API) has loaded
  useEffect(redraw, [redraw, loaded]);

  // Animation loop, only while playing
  useEffect(() => {
    if (!playing) return;
    let last: number | null = null;
    let id = requestAnimationFrame(function step(ts) {
      if (last !== null) cur.current += (Math.min(ts - last, MAX_FRAME_MS) / 1000) * P.tick_rate * speed;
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
  }, [playing, speed, P, redraw]);

  const togglePlay = useCallback(() => {
    if (cur.current >= P.t1) cur.current = P.t0;
    setPlaying((p) => !p);
  }, [P]);

  // Keyboard: space = play/pause, arrows = 5 seconds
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
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [P, seek, togglePlay]);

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
        <div className={styles.hud}>
          <span>
            {t("replay.round")} <b>{P.round}</b>
          </span>
          <span>
            {t("replay.time")} <b>{c.text}</b> {c.ended && t("replay.ended")}
          </span>
          <button type="button" className={styles.goto} title={t("replay.copyTitle")} onClick={copy}>
            {copied ? <Check size={14} aria-hidden /> : <Copy size={14} aria-hidden />}
            {goto}
            {copied && ` ${t("replay.copied")}`}
          </button>
        </div>
      </div>
      <Timeline P={P} tick={tick} onSeek={seek} />
      <canvas ref={canvasRef} className={styles.canvas} width={size.width} height={size.height} />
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
