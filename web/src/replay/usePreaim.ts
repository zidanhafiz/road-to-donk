// Data hook of the pre-aim layer (Phase 7 G6): loads donk's common angles for the map and the viewed
// player's side once the layer is switched on, and hands RadarPlayer everything it needs (layer + toggle).
import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { api, unwrap } from "../api/client";
import { keys } from "../api/queries";
import type { Replay } from "./engine";
import { type PreaimProps, makeLayer } from "./preaim";

/** The viewed (target) player's side in this round: the side whose angles are shown. */
export const viewedSide = (P: Replay | undefined): "CT" | "T" | undefined => {
  const team = P?.players.find((p) => p.target)?.team;
  return team === "CT" || team === "T" ? team : undefined;
};

/** Pre-aim layer for a replay. `on` and `onToggle` come from the page (the URL option ?preaim=1). */
export function usePreaim(P: Replay | undefined, on: boolean, onToggle: () => void): PreaimProps {
  const { t } = useTranslation();
  const map = P?.map;
  const side = viewedSide(P);
  const q = useQuery({
    queryKey: [...keys.all, "preaim", map ?? "", side ?? ""],
    enabled: on && !!map && !!side,
    staleTime: Infinity, // rebuilt only by `road-to-donk preaim` or a new donk demo
    queryFn: async () =>
      unwrap(await api.GET("/api/preaim/{map_name}", { params: { path: { map_name: map! }, query: { side: side! } } })),
  });
  const noData = t("preaim.noData");
  const layer = useMemo(() => (q.data ? makeLayer(q.data, noData) : null), [q.data, noData]);
  return useMemo(
    () => ({ layer: on ? layer : null, on, onToggle, available: !!side && !q.isError }),
    [layer, on, onToggle, side, q.isError],
  );
}
