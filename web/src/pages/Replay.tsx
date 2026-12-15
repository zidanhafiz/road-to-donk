import { useEffect, useMemo } from "react";
import { useTranslation } from "react-i18next";
import { useLocation, useNavigate, useParams, useSearchParams } from "react-router";
import { useGhosts, useMatch, useMatchReview, useMatches, usePlayers, useReferences, useReplay, useRoundReview } from "../api/queries";
import { translated } from "../i18n/deathNote";
import { useFormat } from "../i18n/useFormat";
import { engagementLabel, ghostOptionLabel, groupByEngagement } from "../replay/ghostText";
import { RadarPlayer } from "../replay/RadarPlayer";
import { usePreaim } from "../replay/usePreaim";
import { BAD_LABELS, JUMP_BEFORE_S, REVIEW_PARAMS, parseReviewOptions, withReviewOptions } from "../review/model";
import { FollowNote, RefGhostNote } from "../review/RefGhostNote";
import { type ReferencesState, ReferencesContext, decisionStart, parseFollow, parseRefGhost } from "../review/referenceModel";
import { Ghost, Skull } from "lucide-react";
import { Card, ErrorNotice, Loading, Notice, PageHeader, SelectField } from "../ui";
import { ui } from "../ui/helpers";
import styles from "./Replay.module.css";

type Player = "donk" | "jkowi";
const GHOST_PLAYER: Player = "donk";
const isPlayer = (v: string | null): v is Player => v === "donk" || v === "jkowi";
const intOrUndefined = (v: string | null | undefined) => (v != null && /^\d+$/.test(v) ? Number(v) : undefined);

/**
 * Radar replay page. Everything that picks what is shown lives in the URL, so a link (or an OBS
 * browser source) opens the same view: /replay/<demo>/<round>?player=&ghost=<query>&rank=&t=<tick>
 * plus the Game Review options ?eval=0 (no eval bar), ?moments=0 (no moments panel), ?fog=reality
 * (hindsight), ?card=0 (no round card at the round start), ?coach=1 (coaching mode). The review options
 * stay when moving to another round or match. G10c: ?ref=<death tick>&ex=<n> plays example n of that
 * death's G5 reference case as the ghost, synced at the decision point (instead of ?ghost=); ?follow=<steamid>
 * highlights one player (links of the references sheet).
 * ?preaim=1 adds donk's pre-aim cones at the player's position.
 */
export function Replay() {
  const { t } = useTranslation();
  const fmt = useFormat();
  const navigate = useNavigate();
  const location = useLocation();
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

  /** Go to a view; the player, language and review options are carried over, `extra` adds params. */
  const go = (demo: string | undefined, rnd: number | undefined, extra: Record<string, string | undefined> = {}) => {
    const q = new URLSearchParams();
    const keep = Object.fromEntries(REVIEW_PARAMS.map((k) => [k, search.get(k) ?? undefined]));
    for (const [k, v] of Object.entries({ player: fromUrl ?? undefined, lang: search.get("lang") ?? undefined, ...keep, ...extra })) {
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
  // A reference ghost (?ref=&ex=) replaces an engagement ghost; it starts where its link says (?t=)
  const refGhost = ghost ? undefined : parseRefGhost(search);
  const follow = parseFollow(search);
  // With a ghost: start JUMP_BEFORE_S before the sync point (you first see your enemy); else ?t= or the round start
  const start = ghost ? ghost.first_seen_tick - Math.round(JUMP_BEFORE_S * tickRate) : intOrUndefined(search.get("t"));
  const waitForGhost = !!ghostQuery && ghostsQ.isPending;
  const replay = useReplay(
    waitForGhost ? undefined : demoId,
    round,
    {
      player,
      start,
      ...(ghost ? { ghost_query: ghost.query_id, ghost_rank: ghost.rank } : {}),
      ...(refGhost ? { ref_death: refGhost.death, ref_ex: refGhost.ex } : {}),
    },
  );

  // G6 pre-aim layer ("donk's eyes"), URL option ?preaim=1
  const preaimOn = search.get("preaim") === "1";
  const togglePreaim = () => {
    const q = new URLSearchParams(search);
    if (preaimOn) q.delete("preaim");
    else q.set("preaim", "1");
    navigate({ pathname: location.pathname, search: q.toString() ? `?${q}` : "" }, { replace: true });
  };
  const preaim = usePreaim(replay.data, preaimOn, togglePreaim);
  // G5 references for the coaching card and the moments panel; donk is the reference, not compared
  const refs = useReferences(player === GHOST_PLAYER ? undefined : demoId, player);
  const refState: ReferencesState = {
    cases: refs.data?.cases,
    map: refs.data?.map,
    loading: refs.isPending && player !== GHOST_PLAYER,
    error: refs.error?.message,
    active: refGhost,
    onGhost: (c, n) =>
      go(demoId, c.round, { ref: String(c.death_tick), ex: String(n), t: String(decisionStart(c.decision_tick, tickRate)) }),
  };

  const review = useRoundReview(demoId, round, player);
  const summary = useMatchReview(demoId, player);
  const reviewOptions = useMemo(() => parseReviewOptions(search), [search]);
  /** Change review options in place: the other search params (ghost, t, lang) stay. */
  const setReviewOptions = (patch: Parameters<typeof withReviewOptions>[1]) => {
    const q = withReviewOptions(search, patch);
    navigate({ pathname: location.pathname, search: q.toString() ? `?${q}` : "" }, { replace: true });
  };
  /** " · blunder ×1, mistake ×2" for the round picker (evaluated moments). */
  const roundBadge = (rn: number) => {
    const r = summary.data?.rounds.find((x) => x.round === rn);
    const parts = BAD_LABELS.filter((l) => (r?.labels[l] ?? 0) > 0).map((l) =>
      t("gameReview.roundLabels", { label: translated(t, `gameReview.label.${l}`, l), count: r!.labels[l] }),
    );
    return parts.length ? ` · ${parts.join(", ")}` : "";
  };

  const roundIdx = rounds.findIndex((r) => r.round_num === round);
  const nextRound = roundIdx >= 0 ? rounds[roundIdx + 1]?.round_num : undefined;

  const deaths = (detail.data?.deaths ?? []).filter((d) => d.round === round);
  const error = players.error ?? matches.error ?? detail.error ?? replay.error;

  return (
    <div className={ui.page}>
      <PageHeader title={t("nav.replay")} sub={t("replay.sub")} />
      <div className={styles.pickers}>
        <SelectField label={t("replay.player")} value={player} onChange={(v) => go(undefined, undefined, { player: v })}>
          {(players.data ?? [{ key: player }]).map((p) => (
            <option key={p.key} value={p.key}>
              {p.key}
            </option>
          ))}
        </SelectField>
        <SelectField label={t("replay.match")} value={demoId ?? ""} onChange={(v) => go(v, undefined)}>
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
        </SelectField>
        <SelectField label={t("replay.roundPick")} value={round ?? ""} onChange={(v) => go(demoId, Number(v))}>
          {rounds.map((r) => (
            <option key={r.round_num} value={r.round_num}>
              {t("replay.roundOption", {
                round: r.round_num,
                side: r.side,
                result: translated(t, `result.${r.result}`, r.result),
              })}
              {r.died ? " ✕" : ""}
              {roundBadge(r.round_num)}
            </option>
          ))}
        </SelectField>
      </div>

      <div className={styles.notes}>
        {deaths.map((d) => (
          <p key={d.goto_tick} className={styles.note}>
            <Skull size={15} aria-hidden className={styles.deathIcon} />
            {t("replay.diedTo", {
              player,
              killer: d.killer || d.killer_weapon || "?",
              tags: d.tags.length ? d.tags.map((tag) => translated(t, `tag.${tag}.label`, tag)).join(", ") : t("replay.noTags"),
            })}
          </p>
        ))}

        {player === GHOST_PLAYER ? (
          <p className={styles.note}>
            <Ghost size={15} aria-hidden className={styles.ghostIcon} />
            {t("replay.ghostSelf")}
          </p>
        ) : ghostsQ.data && !groups.length ? (
          <p className={styles.note}>
            <Ghost size={15} aria-hidden className={styles.ghostIcon} />
            {t("replay.ghostNone")}
          </p>
        ) : groups.length ? (
          <div className={styles.ghostRow}>
            <SelectField
              label={
                <span className={styles.ghostLabel}>
                  <Ghost size={14} aria-hidden className={styles.ghostIcon} />
                  {t("replay.ghostFor")}
                </span>
              }
              value={group?.query ?? ""}
              onChange={(v) => go(demoId, round, { ghost: v || undefined })}
            >
              <option value="">{t("replay.noGhost")}</option>
              {groups.map((g) => (
                <option key={g.query} value={g.query}>
                  {engagementLabel(t, fmt, g.first)}
                </option>
              ))}
            </SelectField>
            {group && (
              <fieldset className={styles.fieldset}>
                <legend>{t("replay.ghostSituation")}</legend>
                <div className={styles.options}>
                  {group.options.map((o) => (
                    <label key={o.rank} className={o.rank === ghost?.rank ? styles.optionOn : styles.option}>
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
        {refGhost && replay.data?.ghost?.kind === "reference" && (
          <RefGhostNote ghost={replay.data.ghost} onRemove={() => go(demoId, round, { t: search.get("t") ?? undefined })} />
        )}
        {follow && replay.data && (
          <FollowNote replay={replay.data} sid={follow} onStop={() => go(demoId, round, { t: search.get("t") ?? undefined, ref: search.get("ref") ?? undefined, ex: search.get("ex") ?? undefined })} />
        )}
        {ghost?.loose && (
          <Notice tone="warning">
            <p>{t("replay.loose", { distance: fmt.number(ghost.distance, 1) })}</p>
          </Notice>
        )}
      </div>

      {error ? (
        <ErrorNotice message={error.message} />
      ) : matches.data && !matches.data.matches.length ? (
        <Notice>
          <p>{t("replay.pickMatch")}</p>
        </Notice>
      ) : replay.data ? (
        <div>
          <ReferencesContext.Provider value={player === GHOST_PLAYER ? null : refState}>
            <RadarPlayer
              replay={replay.data}
              review={review.data ?? null}
              options={reviewOptions}
              onOptions={setReviewOptions}
              onNextRound={nextRound != null ? () => go(demoId, nextRound) : undefined}
              follow={follow}
              preaim={preaim}
            />
          </ReferencesContext.Provider>
          {review.error && (
            <Notice tone="warning">
              <p>{t("gameReview.unavailable", { message: review.error.message })}</p>
            </Notice>
          )}
          <p className={ui.caption}>
            {t("replay.help")} {t("gameReview.help")}
          </p>
        </div>
      ) : (
        <Card>
          <Loading rows={4} />
        </Card>
      )}
    </div>
  );
}
