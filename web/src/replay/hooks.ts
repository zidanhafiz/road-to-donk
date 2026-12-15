// React hooks shared by the radar players (the /replay page and the controls-free OBS radar).
import { useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import type { CanvasText, Radars } from "./draw";
import { radarUrl } from "./engine";

/**
 * Radar images of a map (served and cached by the API). Returns a ref to the loaded images and a
 * counter that changes on every image that finishes, so the caller can redraw; `ready` once every
 * needed image has loaded or failed (a missing radar must not block playback).
 */
export function useRadarImages(map: string, hasLower: boolean): { radars: React.RefObject<Radars>; loaded: number; ready: boolean } {
  const radars = useRef<Radars>({ upper: null, lower: null });
  const [state, setState] = useState({ key: "", loaded: 0, settled: 0 });
  const key = `${map}|${hasLower}`;

  useEffect(() => {
    let live = true;
    radars.current = { upper: null, lower: null };
    // counts of an older map do not carry over: they belong to another key
    const count = (ok: boolean) =>
      setState((s) => {
        const base = s.key === key ? s : { key, loaded: 0, settled: 0 };
        return { key, loaded: base.loaded + (ok ? 1 : 0), settled: base.settled + 1 };
      });
    const load = (lower: boolean) => {
      const img = new Image();
      img.onload = () => {
        if (!live) return;
        radars.current = { ...radars.current, [lower ? "lower" : "upper"]: img };
        count(true);
      };
      img.onerror = () => {
        if (live) count(false);
      };
      img.src = radarUrl(map, lower);
    };
    load(false);
    if (hasLower) load(true);
    return () => {
      live = false;
    };
  }, [map, hasLower, key]);

  const current = state.key === key;
  return { radars, loaded: current ? state.loaded : 0, ready: current && state.settled >= (hasLower ? 2 : 1) };
}

/** Translated words drawn on the radar canvas. */
export function useCanvasText(): CanvasText {
  const { t } = useTranslation();
  return useMemo(
    () => ({
      upper: t("replay.upper"),
      lower: t("replay.lower"),
      world: t("replay.world"),
      donkEnemy: t("replay.donkEnemy"),
      donkGhost: t("replay.donkGhost"),
      ghostOf: (name: string) => t("references.ghostOf", { name }),
      refEnemy: t("references.refEnemy"),
    }),
    [t],
  );
}
