import { useEffect, useMemo } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate, useParams, useSearchParams } from "react-router";
import { useGhosts, useMatch, useMatches, usePlayers, useReplay } from "../api/queries";
import { translated } from "../i18n/deathNote";
import { useFormat } from "../i18n/useFormat";
import { engagementLabel, ghostOptionLabel, groupByEngagement } from "../replay/ghostText";
import { RadarPlayer } from "../replay/RadarPlayer";
import styles from "./Replay.module.css";

type Player = "donk" | "jkowi";
const GHOST_PLAYER: Player = "donk";
const isPlayer = (v: string | null): v is Player => v === "donk" || v === "jkowi";
const intOrUndefined = (v: string | null | undefined) => (v != null && /^\d+$/.test(v) ? Number(v) : undefined);

/**
 * Radar replay page. Everything that picks what is shown lives in the URL, so a link (or an OBS
 * browser source) opens the same view: /replay/<demo>/<round>?player=&ghost=<query>&rank=&t=<tick>
 */
export function Replay() {
  const { t } = useTranslation();
  const fmt = useFormat();
  const navigate = useNavigate();
  const params = useParams();
  const [search] = useSearchParams();

  const players = usePlayers();
  const fromUrl = search.get("player");
  const player: Player = isPlayer(fromUrl) ? fromUrl : ((players.data?.find((p) => p.default)?.key as Player) ?? "jkowi");
  const matches = useMatches(player);
  const demoId = params.demoId ?? matches.data?.matches[0]?.demo_id;
  const detail = useMatch(demoId, player);
  const rounds = detail.data?.rounds ?? [];
  const round = intOrUndefined(params.round) ?? rounds[0]?.round_num;

  /** Go to a view; `keep` carries over search params that still apply. */
  const go = (demo: string | undefined, rnd: number | undefined, extra: Record<string, string | undefined> = {}) => {
    const q = new URLSearchParams();
    for (const [k, v] of Object.entries({ player: fromUrl ?? undefined, lang: search.get("lang") ?? undefined, ...extra })) {
      if (v != null) q.set(k, v);
    }
    const path = ["/replay", demo, demo && rnd != null ? String(rnd) : undefined].filter(Boolean).join("/");
    navigate({ pathname: path, search: q.toString() ? `?${q}` : "" }, { replace: !demo || rnd == null });
  };

  // Name the round in the URL once the defaults are known, so the address can be shared as is
  // (acts only while the URL lacks them, so it cannot loop)
  const urlComplete = !!params.demoId && params.round != null;
  useEffect(() => {
    if (urlComplete || !demoId || round == null) return;
    navigate({ pathname: `/replay/${demoId}/${round}`, search: search.toString() ? `?${search}` : "" }, { replace: true });
  }, [urlComplete, demoId, round, search, navigate]);

  const ghostsQ = useGhosts(player === GHOST_PLAYER ? undefined : demoId, round, player);
  const groups = useMemo(() => groupByEngagement(ghostsQ.data ?? []), [ghostsQ.data]);
  const ghostQuery = search.get("ghost") ?? undefined;
  const group = groups.find((g) => g.query === ghostQuery);
  const rank = intOrUndefined(search.get("rank")) ?? 1;
  const ghost = group?.options.find((o) => o.rank === rank) ?? group?.first;

  const tickRate = detail.data?.tick_rate ?? 64;
  // With a ghost: start 3 s before the sync point (you first see your enemy); else ?t= or the round start
  const start = ghost ? ghost.first_seen_tick - Math.round(3 * tickRate) : intOrUndefined(search.get("t"));
  const waitForGhost = !!ghostQuery && ghostsQ.isPending;
  const replay = useReplay(
    waitForGhost ? undefined : demoId,
    round,
    { player, start, ...(ghost ? { ghost_query: ghost.query_id, ghost_rank: ghost.rank } : {}) },
  );

  const deaths = (detail.data?.deaths ?? []).filter((d) => d.round === round);
  const error = players.error ?? matches.error ?? detail.error ?? replay.error;

  return (
    <section>
      <h1>{t("nav.replay")}</h1>
      <div className={styles.pickers}>
        <label className={styles.field}>
          {t("replay.player")}
          <select value={player} onChange={(e) => go(undefined, undefined, { player: e.target.value })}>
            {(players.data ?? [{ key: player }]).map((p) => (
              <option key={p.key} value={p.key}>
                {p.key}
              </option>
            ))}
          </select>
        </label>
        <label className={styles.field}>
          {t("replay.match")}
          <select value={demoId ?? ""} onChange={(e) => go(e.target.value, undefined)}>
            {(matches.data?.matches ?? []).map((m) => (
              <option key={m.demo_id} value={m.demo_id}>
                {t("replay.matchOption", {
                  no: m.match_no,
                  map: m.map,
                  score: `${m.rounds_won}-${m.rounds_lost}`,
                  source: m.source,
                  demo: m.demo_id,
                })}
              </option>
            ))}
          </select>
        </label>
        <label className={styles.field}>
          {t("replay.roundPick")}
          <select value={round ?? ""} onChange={(e) => go(demoId, Number(e.target.value))}>
            {rounds.map((r) => (
              <option key={r.round_num} value={r.round_num}>
                {t("replay.roundOption", {
                  round: r.round_num,
                  side: r.side,
                  result: translated(t, `result.${r.result}`, r.result),
                })}
                {r.died ? " ✕" : ""}
              </option>
            ))}
          </select>
        </label>
      </div>

      {deaths.map((d) => (
        <p key={d.goto_tick} className={styles.caption}>
          {t("replay.diedTo", {
            player,
            killer: d.killer || d.killer_weapon || "?",
            tags: d.tags.length ? d.tags.map((tag) => translated(t, `tag.${tag}.label`, tag)).join(", ") : t("replay.noTags"),
          })}
        </p>
      ))}

      {player === GHOST_PLAYER ? (
        <p className={styles.caption}>{t("replay.ghostSelf")}</p>
      ) : ghostsQ.data && !groups.length ? (
        <p className={styles.caption}>{t("replay.ghostNone")}</p>
      ) : groups.length ? (
        <div className={styles.ghostRow}>
          <label className={styles.field}>
            {t("replay.ghostFor")}
            <select
              value={group?.query ?? ""}
              onChange={(e) => go(demoId, round, { ghost: e.target.value || undefined })}
            >
              <option value="">{t("replay.noGhost")}</option>
              {groups.map((g) => (
                <option key={g.query} value={g.query}>
                  {engagementLabel(t, fmt, g.first)}
                </option>
              ))}
            </select>
          </label>
          {group && (
            <fieldset className={styles.field} style={{ border: 0, padding: 0, margin: 0 }}>
              <legend style={{ padding: 0, marginBottom: 4 }}>{t("replay.ghostSituation")}</legend>
              <div className={styles.options}>
                {group.options.map((o) => (
                  <label key={o.rank}>
                    <input
                      type="radio"
                      name="ghost-rank"
                      checked={o.rank === ghost?.rank}
                      onChange={() => go(demoId, round, { ghost: group.query, rank: String(o.rank) })}
                    />
                    {ghostOptionLabel(t, fmt, o)}
                  </label>
                ))}
              </div>
            </fieldset>
          )}
        </div>
      ) : null}
      {ghost?.loose && <p className={styles.loose}>{t("replay.loose", { distance: fmt.number(ghost.distance, 1) })}</p>}

      {error ? (
        <p role="alert">{t("common.error", { message: error.message })}</p>
      ) : matches.data && !matches.data.matches.length ? (
        <p>{t("replay.pickMatch")}</p>
      ) : replay.data ? (
        <>
          <RadarPlayer replay={replay.data} />
          <p className={styles.caption} style={{ marginTop: 8 }}>
            {t("replay.help")}
          </p>
        </>
      ) : (
        <p>{t("common.loading")}</p>
      )}
    </section>
  );
}
