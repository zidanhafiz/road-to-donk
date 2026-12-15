import { useCallback, useEffect, useRef, useState } from "react";
import { type CoachStop, coachSpeed, passedStop } from "../review/coach";
import { canvasSize, drawFrame } from "./draw";
import type { Replay } from "./engine";
import type { FogMode } from "./fog";
import { useCanvasText, useRadarImages } from "./hooks";
import { type Clip, type Playhead, step } from "./playback";

export interface RadarCanvasProps {
  replay: Replay;
  /** part of the round that plays; playback starts at clip.from */
  clip: Clip;
  /** start playing as soon as the radar images are in */
  autoplay?: boolean;
  /** 1 = real time */
  speed?: number;
  /** start the clip again after its end (after a short hold) */
  loop?: boolean;
  /** CSS size of the canvas; its drawing resolution stays the radar's (1024 px per level) */
  width: number;
  height: number;
  className?: string;
  /** fog of war mode (off when undefined or without fog data) */
  fog?: FogMode;
  /** called on every drawn frame with the tick shown (keep it cheap: it runs at the display's frame rate) */
  onTick?: (tick: number) => void;
  /** coaching mode: slow down before these stops and pause at each (review/coach.ts) */
  stops?: CoachStop[];
  /** the stop playback paused at (its index in `stops`), null when playback goes on */
  onStop?: (index: number | null) => void;
}

const NO_STOPS: CoachStop[] = [];

/**
 * The radar replay canvas alone, without controls (OBS views). Plays with requestAnimationFrame;
 * space toggles play/pause (and continues from a coaching stop) and R restarts the clip (OBS
 * "Interact"). Names are drawn with fillText only.
 */
export function RadarCanvas({
  replay: P,
  clip,
  autoplay = false,
  speed = 1,
  loop = false,
  fog,
  width,
  height,
  className,
  onTick,
  stops = NO_STOPS,
  onStop,
}: RadarCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const head = useRef<Playhead>({ tick: clip.from, heldMs: 0 });
  const [playing, setPlaying] = useState(autoplay);
  const text = useCanvasText();
  const { radars, loaded, ready } = useRadarImages(P.map, P.has_lower);
  const { from, to } = clip;

  const redraw = useCallback(() => {
    const ctx = canvasRef.current?.getContext("2d");
    if (ctx) drawFrame(ctx, P, head.current.tick, radars.current, text, { fog });
    onTick?.(head.current.tick);
  }, [P, radars, text, onTick, fog]);

  // A new round or clip: back to the clip start (play state is kept; remount with a key to reset it)
  useEffect(() => {
    head.current = { tick: from, heldMs: 0 };
  }, [P, from, to]);

  useEffect(redraw, [redraw, loaded, from, to]);

  // Animation loop: only while playing and once the radar images are in (an OBS scene starts on a full map)
  useEffect(() => {
    if (!playing || !ready) return;
    let last: number | null = null;
    let id = requestAnimationFrame(function frame(ts) {
      const was = head.current.tick;
      const next = step(head.current, last === null ? 0 : ts - last, P.tick_rate, coachSpeed(stops, was, speed), { from, to }, loop);
      last = ts;
      const hit = passedStop(stops, was, next.tick);
      head.current = hit ? { tick: hit.tick, heldMs: 0 } : { tick: next.tick, heldMs: next.heldMs };
      redraw();
      if (hit) {
        setPlaying(false);
        onStop?.(stops.indexOf(hit));
      } else if (next.done) setPlaying(false);
      else id = requestAnimationFrame(frame);
    });
    return () => cancelAnimationFrame(id);
  }, [playing, ready, speed, loop, from, to, P, redraw, stops, onStop]);

  // Keyboard (OBS "Interact" window): space = play/pause, R = restart the clip
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.altKey || e.ctrlKey || e.metaKey) return;
      if (e.code === "Space") {
        e.preventDefault();
        if (head.current.tick >= to) head.current = { tick: from, heldMs: 0 };
        onStop?.(null);
        setPlaying((p) => !p);
      } else if (e.code === "KeyR") {
        head.current = { tick: from, heldMs: 0 };
        onStop?.(null);
        redraw();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [from, to, redraw, onStop]);

  const size = canvasSize(P);
  return <canvas ref={canvasRef} className={className} width={size.width} height={size.height} style={{ width, height }} />;
}
