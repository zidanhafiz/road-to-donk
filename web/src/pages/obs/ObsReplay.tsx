import { useCallback, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { useParams, useSearchParams } from "react-router";
import { useGhosts, useMatch, usePlayers, useReplay } from "../../api/queries";
import { translated } from "../../i18n/deathNote";
import { useFormat } from "../../i18n/useFormat";
import { REPLAY_RADAR_BOX, fitSize } from "../../obs/layout";
import { mapName } from "../../obs/matchCard";
import { ObsMessage, ObsStage } from "../../obs/ObsStage";
import { type Player, intParam, isTransparent, parseReplayOptions } from "../../obs/params";
import { canvasSize } from "../../replay/draw";
import { type Replay, clock } from "../../replay/engine";
import { groupByEngagement } from "../../replay/ghostText";
import { clipRange } from "../../replay/playback";
import { RadarCanvas } from "../../replay/RadarCanvas";
import styles from "./ObsReplay.module.css";

const GHOST_PLAYER: Player = "donk";

/** The overlay bar: who, map, round, clock; with a ghost its line, legend and how comparable it is. Text only. */
export function ReplayOverlay({
  replay: P,
  clockText,
  ended,
  ghostLoose,
  ghostMissing,
}: {
  replay: Replay;
  clockText: string;
  ended: boolean;
  /** the ghost's situation is only roughly comparable (the API's loose flag) */
  ghostLoose?: boolean;
  ghostMissing?: boolean;
}) {
  const { t } = useTranslation();
  const fmt = useFormat();
  const G = P.ghost;
  return (
    <div className={styles.bar}>
      <div className={styles.chip}>
        <div className={styles.headline}>
          <span className={styles.who}>{P.target_name}</span>
          <span>{mapName(P.map)}</span>
          <span className={styles.sep}>·</span>
          <span>{t("obs.replay.round", { round: P.round })}</span>
          <span className={styles.sep}>·</span>
          <span className={styles.clock}>{clockText}</span>
          {ended && <span className={styles.ended}>{t("obs.replay.roundOver")}</span>}
        </div>
        {G && (
          <div className={styles.sub}>
            {t("replay.ghostInfo", {
              who: translated(t, `group.donk ${G.source === "pro" ? "pro" : "FACEIT"}`, G.source),
              demo: G.demo_id,
              round: G.round,
              outcome: translated(t, `duel.${G.outcome}`, G.outcome),
              distance: fmt.number(G.distance, 2),
            })}
          </div>
        )}
        {G && ghostLoose && <div className={`${styles.sub} ${styles.warn}`}>{t("obs.replay.loose")}</div>}
        {ghostMissing && <div className={styles.sub}>{t("obs.ghostMissing")}</div>}
      </div>
      <div className={`${styles.chip} ${styles.legend}`}>
        <span>
          <span className={styles.dot} style={{ background: "var(--c-ct)" }} />
          CT
        </span>
        <span>
          <span className={styles.dot} style={{ background: "var(--c-t)" }} />T
        </span>
        <span>
          <span className={styles.dot} style={{ background: "#fff", boxShadow: "0 0 0 3px var(--obs-ink-2)" }} />
          {t("obs.replay.you")}
        </span>
        {G && (
          <>
            <span>
              <span className={styles.dot} style={{ background: "var(--c-ghost)" }} />
              {t("obs.replay.ghost")}
            </span>
            <span>
              <span className={styles.ring} />
              {t("obs.replay.ghostEnemy")}
            </span>
          </>
        )}
      </div>
    </div>
  );
}

/** Radar and overlay of one loaded round; the clock is re-rendered only when its text changes. */
function Stage({
  replay: P,
  from,
  to,
  autoplay,
  speed,
  loop,
  fog,
  ghostLoose,
  ghostMissing,
  transparent,
}: {
  replay: Replay;
  from?: number;
  to?: number;
  autoplay: boolean;
  speed: number;
  loop: boolean;
  fog?: "reality" | "view";
  ghostLoose?: boolean;
  ghostMissing: boolean;
  transparent: boolean;
}) {
  // the clip starts where /replay would start (ghost: JUMP_BEFORE_S before the sync point; else ?t=), unless ?from=
  const clip = useMemo(() => clipRange(P, from ?? P.start, to), [P, from, to]);
  const [shown, setShown] = useState(() => clock(P, clip.from));
  const onTick = useCallback(
    (tick: number) => {
      const c = clock(P, tick);
      setShown((s) => (s.text === c.text && s.ended === c.ended ? s : c));
    },
    [P],
  );
  const size = fitSize(canvasSize(P), REPLAY_RADAR_BOX);
  return (
    <div className={transparent ? styles.clear : undefined}>
      <ReplayOverlay replay={P} clockText={shown.text} ended={shown.ended} ghostLoose={ghostLoose} ghostMissing={ghostMissing} />
      <div className={styles.radar}>
        <RadarCanvas
          key={`${P.map}-${P.round}-${clip.from}-${clip.to}-${autoplay}`}
          className={styles.canvas}
          replay={P}
          clip={clip}
          autoplay={autoplay}
          speed={speed}
          loop={loop}
          fog={fog}
          width={size.width}
          height={size.height}
          onTick={onTick}
        />
      </div>
    </div>
  );
}

/**
 * /obs/replay/:demoId/:round — the radar replay for an OBS browser source. Same picks as /replay
 * (?player=&ghost=&rank=&t=) plus ?autoplay=1 ?speed= ?loop=1 ?from= ?to= (ticks), ?fog=reality|view,
 * ?transparent=1, ?lang=.
 */
export function ObsReplay() {
  const { t } = useTranslation();
  const params = useParams();
  const [search] = useSearchParams();
  const o = useMemo(() => parseReplayOptions(search), [search]);
  const transparent = isTransparent(search);
  const demoId = params.demoId;
  const round = intParam(params.round);

  const players = usePlayers();
  const player: Player = o.player ?? ((players.data?.find((p) => p.default)?.key as Player | undefined) ?? "jkowi");
  const detail = useMatch(demoId, player);

  const ghostsQ = useGhosts(o.ghost && player !== GHOST_PLAYER ? demoId : undefined, round, player);
  const group = useMemo(() => groupByEngagement(ghostsQ.data ?? []).find((g) => g.query === o.ghost), [ghostsQ.data, o.ghost]);
  const ghost = group?.options.find((r) => r.rank === o.rank) ?? group?.first;
  const ghostMissing = !!o.ghost && (player === GHOST_PLAYER || (ghostsQ.isSuccess && !ghost));

  // same start as /replay, so both share the cached round
  const tickRate = detail.data?.tick_rate ?? 64;
  const start = ghost ? ghost.first_seen_tick - Math.round(JUMP_BEFORE_S * tickRate) : o.t;
  const waiting = (!!ghost && detail.isPending) || (!!o.ghost && !ghostMissing && ghostsQ.isPending);
  const replay = useReplay(waiting || round == null ? undefined : demoId, round, {
    player,
    start,
    ...(ghost ? { ghost_query: ghost.query_id, ghost_rank: ghost.rank } : {}),
  });

  const error = replay.error ?? (ghostsQ.error && !ghostMissing ? ghostsQ.error : null);
  return (
    <ObsStage>
      {!demoId || round == null ? (
        <ObsMessage role="alert">{t("obs.badRound")}</ObsMessage>
      ) : error ? (
        <ObsMessage role="alert">{t("common.error", { message: error.message })}</ObsMessage>
      ) : replay.data ? (
        <Stage
          replay={replay.data}
          from={o.from}
          to={o.to}
          autoplay={o.autoplay}
          speed={o.speed}
          loop={o.loop}
          fog={o.fog}
          ghostLoose={!!ghost?.loose}
          ghostMissing={ghostMissing}
          transparent={transparent}
        />
      ) : (
        <ObsMessage role="status">{t("common.loading")}</ObsMessage>
      )}
    </ObsStage>
  );
}
