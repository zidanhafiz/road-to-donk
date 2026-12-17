"""Pydantic response models. The frontend's TypeScript types are generated from these (OpenAPI).

Keys and values are stable English identifiers (tags such as `moving_shot`, results such as `win`);
the frontend translates them for display. Text written by people or models (player names, the AI
coach review) is passed through as is.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from road_to_donk.coach import CoachReview
from road_to_donk.review_ai import MatchReview, RoundExplanation
from road_to_donk.settings import AiMode, AiModel
from road_to_donk.labels import NOTE_MAX

Result = Literal["win", "loss", "draw"]
DateSource = Literal["manual", "faceit", "estimate"]  # match_dates.SOURCES
Side = Literal["CT", "T"]
Group = Literal["jkowi", "donk FACEIT", "donk pro"]
CompareRow = Literal["this_match", "other_matches", "donk_faceit", "donk_faceit_map"]
TagPct = dict[str, float | None]  # death tag -> % of deaths by enemies


class Health(BaseModel):
    status: str
    app: Literal["road-to-donk"] = Field(description="lets the launcher tell this server from another program on the port")
    version: str
    code: str = Field(description="fingerprint of the Python code this server started with (appinfo.code_fingerprint)")
    parse_version: int = Field(description="config.PARSE_VERSION")
    analysis_version: int = Field(description="config.ANALYSIS_VERSION")
    has_data: bool


class ServerStop(BaseModel):
    stopping: bool


class PlayerInfo(BaseModel):
    key: str
    matches: int
    default: bool


# --- Matches ---------------------------------------------------------------------------

class MatchRow(BaseModel):
    demo_id: str
    player: str
    source: Literal["faceit", "pro"]
    map: str
    match_no: int
    played_at: str = Field(description="start time, ISO 8601 UTC: entered by hand, else FACEIT start, else the "
                           "demo file time (an estimate); the UI shows it in local time")
    date_source: DateSource
    date_known: bool = Field(description="date_source is not estimate")
    started_at: str | None
    faceit_match_id: str | None
    faceit_url: str | None
    rounds: int
    rounds_won: int
    rounds_lost: int
    result: Result
    kills: int | None
    deaths: int | None
    engaged: int | None = Field(description="engagements where the player shot at or damaged that enemy")
    xh_deg: float | None = Field(description="median crosshair error (deg) at first sight, crosshair appearances")
    ttd_ms: float | None = Field(description="median time-to-damage (ms), server side")
    acc_pct: float | None = Field(description="% first shots at accurate speed")
    duel_win_pct: float | None
    top_tag: str | None = Field(description="most frequent death tag in this match, not_traded excluded")
    top_tag_n: int | None


class RecentForm(BaseModel):
    matches: int
    ttd_ms: float | None
    acc_pct: float | None
    donk_ttd_ms: float | None
    donk_acc_pct: float | None


class MatchList(BaseModel):
    player: str
    matches: list[MatchRow]
    recent: RecentForm | None = Field(description="last 5 matches vs donk FACEIT; null without matches")


class MechanicsRow(BaseModel):
    row: CompareRow
    engaged: int
    xh_med_deg: float | None
    ttd_med_ms: float | None
    tts_med_ms: float | None
    pct_acc_speed: float | None
    pct_edge: float | None
    pct_duel_win: float | None


StatsRowKey = Literal["this_match", "other_matches", "donk_faceit_map", "donk_faceit", "donk_pro"]


class StatsRow(BaseModel):
    """One row of the Mechanics tabs (match_stats.rates plus the ray-cast columns). Rates are pooled over the
    row's demos; None = no data (no rounds, no shots, no ray-cast analysis)."""

    row: StatsRowKey
    matches: int
    rounds: int
    kills: int
    deaths: int
    assists: int
    # General
    kpr: float | None
    dpr: float | None
    kd: float | None
    adr: float | None
    kast_pct: float | None
    hs_kill_pct: float | None
    multikill_pct: float | None
    open_att: int
    open_won: int
    open_win_pct: float | None
    open_att_pct: float | None
    survived_pct: float | None
    # Aim (ray-cast columns: the mechanics table's definitions)
    engaged: int
    xh_med_deg: float | None
    ttd_med_ms: float | None
    tts_med_ms: float | None
    pct_acc_speed: float | None
    pct_edge: float | None
    pct_duel_win: float | None
    acc_pct: float | None
    first_acc_pct: float | None
    spray_acc_pct: float | None
    head_acc_pct: float | None
    # Utility
    flashes: int = Field(description="flashes thrown (estimate); the per-flash columns are shown for small counts too")
    flashes_pr: float | None
    enemies_per_flash: float | None
    blind_s_per_flash: float | None
    team_per_flash: float | None
    flash_assists_pr: float | None
    util_dmg_pr: float | None
    smokes_pr: float | None
    he_pr: float | None
    fire_pr: float | None
    util_at_death: float | None
    # Trades
    trade_kills_pr: float | None
    trade_ms: float | None
    traded_death_pct: float | None
    trade_chances: int | None = Field(description="None when no demo of the row has ray-cast analysis")
    trade_chances_won: int | None
    trade_chance_pct: float | None
    # Clutches
    clutch_att: int
    clutch_won: int
    clutch_pct: float | None
    clutch_kills_per: float | None
    clutch_saved: int
    clutch_1_att: int
    clutch_1_won: int
    clutch_2_att: int
    clutch_2_won: int
    clutch_3p_att: int
    clutch_3p_won: int


class MatchStats(BaseModel):
    map: str
    compare_row: StatsRowKey | None = Field(description="the donk row this match is coloured against")
    min_n: int = Field(description="won/attempts stats below this many attempts are not coloured (STATS_MIN_N)")
    rows: list[StatsRow]


class TagCompare(BaseModel):
    tag: str
    n_this: int
    deaths_this: int
    pct_this: float | None
    pct_other_matches: float | None
    pct_donk_faceit: float | None


class DeathFacts(BaseModel):
    """See match_report.death_facts. A key is present only when it applies."""
    saw_first_s: float | None = None
    seen_first_s: float | None = None
    killer_never_seen: bool | None = None
    killer_watched_s: float | None = None
    killer_at_edge: bool | None = None
    last_shot_speed: int | None = None
    last_shot_weapon: str | None = None
    crossfire_viewers: int | None = None
    flashed_by: Literal["enemy", "team", "self"] | None = None
    teammates_alive: int | None = None
    after_round_end: bool | None = None


class Death(BaseModel):
    """One death of the player. The list is ordered by `cost_rank` (win probability lost, G9a)."""
    rank: int = Field(description="the death's number in the AI coach input (tag priority, then round); "
                                  "coach reviews refer to deaths by it")
    cost_rank: int = Field(description="1 = costliest: position by win probability lost (the list order)")
    round: int
    time: str = Field(description="m:ss since freeze time ended")
    side: Side | None
    killer: str | None
    killer_weapon: str | None
    headshot: bool | None
    kill_type: str | None = Field(description="enemy | team | self | world ...")
    tags: list[str]
    priority: float
    facts: DeathFacts
    goto_tick: int = Field(description="5 s before the death, for the demo_gototick console command")
    death_tick: int = Field(description="tick of the death; with the demo it names the death (labels)")
    wp_before: float | None = Field(description="win probability (0-1) of the player's team just before the "
                                                "death; null when the death has no win probability (after "
                                                "the round was decided)")
    wp_after: float | None = Field(description="the same just after the death")
    wp_lost: float | None = Field(description="wp_before - wp_after")
    wp_n: int | None = Field(description="state points in the table cell after the death; null when that "
                                         "state is terminal (last one alive on the team: round lost)")
    label: MomentLabel | None = Field(description="G3 label of the death moment (G9b); null without one")
    moment_idx: int | None = Field(description="the death moment's idx in its round (Game Review)")
    reference: DeathReference | None = Field(description="the short G5 reference result (G9b); null when the "
                                                         "death has no reference case")


class DeathCost(BaseModel):
    cost_rank: int
    round: int
    time: str
    wp_before: float
    wp_after: float
    wp_lost: float


class DeathSummary(BaseModel):
    """What the deaths of the match cost in win probability (death_cost.py)."""
    wp_lost_total: float | None = Field(description="sum of wp_lost over deaths with a win probability: "
                                                    "rounds lost through deaths in expectation (1 = one round)")
    deaths_with_wp: int
    costliest: list[DeathCost] = Field(description="the costliest deaths (config.DEATH_SUMMARY_TOP), costliest first")
    labels: dict[str, int] = Field(description="G3 label -> deaths with that label (G9b)")
    deaths_avoidable: int = Field(description="deaths labelled mistake or blunder (config.AVOIDABLE_LABELS)")
    wp_lost_avoidable: float | None = Field(description="the part of wp_lost_total from avoidable deaths; null "
                                                        "when no death has a win probability")


class RoundRow(BaseModel):
    round_num: int
    side: Side
    result: Literal["win", "loss"]
    kills: int
    died: bool
    tags: list[str] | None
    death_tick: int | None
    goto_tick: int | None
    duels: int
    duels_won: int
    freeze_end_tick: int
    end_tick: int


class MatchDetail(BaseModel):
    match: MatchRow
    playdemo: str = Field(description="argument for the CS2 console command playdemo")
    tick_rate: float
    mechanics: list[MechanicsRow]
    death_tags: list[TagCompare]
    deaths: list[Death]
    death_summary: DeathSummary
    rounds: list[RoundRow]
    references_error: str | None = Field(description="why the deaths have no reference results (the build "
                                                     "failed); null when they were read (raw tool output)")
    references_state: Literal["fresh", "missing", "stale", "none"] = Field(
        description="fresh: deaths carry their references; missing / stale: not built yet or out of date, so "
                    "deaths have none: GET /api/references builds them; none: the reference player (donk)")


# --- AI coach ----------------------------------------------------------------------------

class CoachResult(BaseModel):
    review: CoachReview
    passed: bool = Field(description="false: the review failed the number/reference check after the retries")
    problems: list[str] = Field(description="what the last check found (empty when passed)")
    model: str
    fallback_models: list[str] = Field(description="models that served instead of `model` (server-side fallback)")
    attempts: int
    input_tokens: int
    output_tokens: int
    created_at: str
    stale: bool = Field(description="made with an older input or prompt version")
    lang: str = Field(description="language the review is written in (en, id)")


class CoachState(BaseModel):
    available: bool = Field(description="an Anthropic API key is configured (LLM_API_KEY)")
    model: str
    cost_hint: str | None = Field(description="rough price per review, shown before asking for confirmation")
    result: CoachResult | None


# --- Death tag labels (Phase 7 G0, labels.py) ---------------------------------------------

Verdict = Literal["correct", "wrong"]


class DeathTagLabel(BaseModel):
    """The user's verdict on one tag of one death (a row of labels/death_tags.csv)."""
    round_num: int
    death_tick: int
    tag: str
    verdict: Verdict = Field(description="correct: the tag describes what happened; wrong: it does not")
    note: str | None
    labeled_at: str = Field(description="UTC time of the last change")


class DeathTagLabelSet(BaseModel):
    round_num: int
    death_tick: int
    tag: str = Field(description="a tag the death carries")
    verdict: Verdict | None = Field(description="null removes the label")
    note: str | None = Field(None, max_length=NOTE_MAX * 2, description=f"trimmed to one line of {NOTE_MAX} characters")


class LabelsUpdate(BaseModel):
    labels: list[DeathTagLabelSet] = Field(min_length=1, max_length=500)


class MatchDateUpdate(BaseModel):
    played_at: str | None = Field(description="start time, ISO 8601 with a time zone (e.g. 2026-12-14T21:30:00+07:00); "
                                  "null removes the entered date (back to FACEIT or the estimate)")


# --- Ghost donk --------------------------------------------------------------------------

class GhostOption(BaseModel):
    """One of the k donk engagements nearest to one engagement of the player (ghost.ghost_table)."""
    model_config = ConfigDict(extra="ignore")
    query_id: str
    rank: int
    distance: float
    loose: bool = Field(description="distance above GHOST_LOOSE_DISTANCE: only a rough comparison")
    round_num: int
    round_time: float
    first_seen_tick: int
    side: Side
    mates_alive: int
    enemies_alive: int
    weapon_class: str
    team_equip: float | None
    bomb_planted: int | None
    util_he: int | None
    util_flash: int | None
    util_smoke: int | None
    util_fire: int | None
    p_place: str | None
    e_place: str | None
    outcome: str
    ttd_ms: float | None
    ghost_id: str
    ghost_demo: str
    ghost_source: Literal["faceit", "pro"]
    ghost_round: int
    ghost_round_time: float
    ghost_p_place: str | None
    ghost_e_place: str | None
    ghost_weapon_class: str
    ghost_team_equip: float | None
    ghost_bomb_planted: int | None
    ghost_util_he: int | None
    ghost_util_flash: int | None
    ghost_util_smoke: int | None
    ghost_util_fire: int | None
    ghost_outcome: str
    ghost_ttd_ms: float | None


# --- Replay (schema for docs and TypeScript; the endpoint skips per-request validation) -----

Position = list[float] | None  # [px, py, yaw_deg, health, level] at a frame, null when dead/absent


class ReplayPlayer(BaseModel):
    sid: str
    name: str
    team: Side
    target: bool
    pos: list[Position]


class ReplayKill(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    tick: int
    a: str = Field(description="attacker name")
    v: str = Field(description="victim name")
    attacker_sid: str | None = Field(alias="as")
    victim_sid: str = Field(alias="vs")
    w: str = Field(description="weapon")
    hs: bool
    px: float
    py: float
    lvl: int


class ReplayShot(BaseModel):
    tick: int
    s: str = Field(description="shooter steamid")


class ReplaySmoke(BaseModel):
    start_tick: int
    end_tick: int
    px: float
    py: float
    lvl: int


class TargetDeath(BaseModel):
    tick: int
    tags: list[str]


class GhostTrack(BaseModel):
    team: Side
    pos: list[Position]


class GhostKill(BaseModel):
    t: float = Field(description="replay tick")
    donk_died: bool
    w: str
    px: float
    py: float
    lvl: int


class ReplayGhost(BaseModel):
    """A player of another demo played over this round (replay.py: an engagement ghost of donk, or a
    G5 reference example)."""
    frames: list[float] = Field(description="replay ticks of the ghost frames")
    step: float
    seen: int = Field(description="replay tick where the ghost is synced: both first-seen moments (engagement) "
                                  "or both decision points (reference)")
    donk: GhostTrack = Field(description="the ghost player (donk for an engagement ghost)")
    enemy: GhostTrack = Field(description="the ghost player's enemy (engagement or first contact)")
    kills: list[GhostKill]
    shots: list[float]
    source: Literal["faceit", "pro"]
    demo_id: str
    round: int
    outcome: str = Field(description="duel outcome (engagement ghost) or the example's choice (reference)")
    distance: float
    kind: Literal["engagement", "reference"]
    sync: Literal["first_seen", "decision"]
    name: str = Field(description="the ghost player's name in its demo")
    is_donk: bool
    choice: RefChoice | None = Field(description="reference: the example's choice from its decision point")
    wp_delta: float | None = Field(description="reference: the example's win probability change")


class FogEnemy(BaseModel):
    """What the target player knew about one enemy, per frame (replay.build_fog)."""
    sid: str
    states: str = Field(description="one digit per frame: 0 unknown, 1 radar memory (drawn at the last known "
                                    "position), 2 on the team radar now, 3 seen by the player (ray-cast)")
    memory: list[list[float]] = Field(description="[frame, px, py, lvl, tick] where a radar-memory stretch starts or "
                                                  "its last known position changes; holds until the next entry")


class ReplayFog(BaseModel):
    viewer: str = Field(description="steamid of the player whose knowledge this is (the target)")
    memory_s: float = Field(description="seconds a radar contact is remembered (RADAR_MEMORY_SECONDS)")
    enemies: list[FogEnemy]


class Replay(BaseModel):
    map: str
    round: int
    tick_rate: float
    t0: int = Field(description="freeze end tick")
    t1: int = Field(description="official round end tick")
    round_end: int
    start: int = Field(description="tick to start playing from")
    frames: list[int] = Field(description="ticks of the position frames (every 4th tick)")
    players: list[ReplayPlayer]
    kills: list[ReplayKill]
    shots: list[ReplayShot]
    smokes: list[ReplaySmoke]
    target_deaths: list[TargetDeath]
    target_name: str
    has_lower: bool = Field(description="the map has a lower-level radar (two radars side by side)")
    smoke_r: float = Field(description="smoke radius in radar pixels")
    ghost: ReplayGhost | None
    fog: ReplayFog | None = Field(description="fog of war of the target player; null when the demo has no "
                                              "visibility data for this player")


# --- Game review (Phase 7 G10, review.py) ----------------------------------------------------

MomentType = Literal["duel", "kill", "death", "plant", "grenade", "no_contact"]
MomentLabel = Literal["blunder", "mistake", "inaccuracy", "neutral", "great", "good"]
ParamValue = float | int | str | bool | None


class EvalStep(BaseModel):
    """One step of the eval bar: the player's team win probability from this tick to the next step."""
    tick: int
    clock_s: float = Field(description="seconds since freeze end")
    event: Literal["freeze_end", "kill", "plant", "round_end"]
    wp: float = Field(description="win probability (0-1) of the player's team; round_end: 1 won, 0 lost")
    wp_n: int | None = Field(description="state points in the table cell; null for a terminal state")
    wp_level: int = Field(description="backoff level of the cell (0 = full key); -1 = terminal (decided by rule)")
    alive_own: int
    alive_enemy: int
    bomb_planted: bool


class ReviewItem(BaseModel):
    """One review text (review_text.py, G7): a template key of the frontend `review` locale namespace,
    its params, and whether it is hindsight (a fact the player did not have at that moment)."""
    key: str = Field(description="leaf key of the review namespace, e.g. moment.death.change")
    params: dict[str, int | str] = Field(description="exactly the template's params: whole numbers or enum values")
    hindsight: bool = Field(description="true for hindsight.* keys; shown apart from the rest")


class ReviewMoment(BaseModel):
    """One moment of the player (moments.py). Keys are stable English identifiers; texts are in the locales."""
    idx: int = Field(description="order within the round")
    type: MomentType
    tick: int
    clock_s: float | None
    label: MomentLabel
    evaluated: bool = Field(description="false for grenade and no_contact: nothing in them is judged")
    reasons: list[str] = Field(description="keys that made the label")
    context: list[str] = Field(description="other notable facts")
    params: dict[str, dict[str, ParamValue]] = Field(description="key -> its numbers (reason and context keys)")
    wp_before: float | None
    wp_after: float | None
    wp_delta: float | None = Field(description="wp_after - wp_before (player's team)")
    wp_n: int | None
    first_seen_tick: int | None = Field(description="the linked engagement's first-seen tick")
    goto_tick: int = Field(description="for demo_gototick: REWIND_SECONDS before first-seen (or the moment)")
    opponent: str | None = Field(description="name of the other player of a kill, death or duel")
    weapon: str | None
    grenade: str | None
    trade: Literal["gave", "received"] | None
    team_kill: bool
    after_round_end: bool
    text: list[ReviewItem] = Field(description="G7 sentences of the moment: headline, verdict, reasons, "
                                               "context, then hindsight")


class RoundReview(BaseModel):
    demo_id: str
    round: int
    player: str
    player_name: str
    side: Side | None
    result: Literal["win", "loss"] | None
    buy: Literal["eco", "force", "full"] | None = Field(description="buy class of the player's team at freeze end")
    tick_rate: float
    steps: list[EvalStep] = Field(description="eval bar; empty for a round without win probability (knife round)")
    moments: list[ReviewMoment]
    decisive_idx: int | None = Field(description="idx of the evaluated moment with the largest change of the "
                                                 "shown (5 %-rounded) win probability; null when none changes it")
    card: list[ReviewItem] = Field(description="round card texts (G7): header, decisive moment, how the round went")


class DecisiveMoment(BaseModel):
    idx: int
    type: MomentType
    label: MomentLabel
    tick: int
    clock_s: float | None
    wp_before: float | None
    wp_after: float | None
    wp_delta: float | None


class RoundSummary(BaseModel):
    round: int
    side: Side
    result: Literal["win", "loss"]
    moments: int
    labels: dict[str, int] = Field(description="label -> count of evaluated moments")
    decisive: DecisiveMoment | None


class MatchReviewSummary(BaseModel):
    demo_id: str
    player: str
    labels: dict[str, int] = Field(description="label -> count of evaluated moments in the match")
    rounds: list[RoundSummary]


# --- Progress, vs donk, FACEIT ---------------------------------------------------------------

class ProgressRow(BaseModel):
    model_config = ConfigDict(extra="ignore")
    demo_id: str
    match_no: int
    played_at: str
    date_known: bool
    map: str
    rounds_won: int
    rounds_lost: int
    result: Result
    ttd_ms: float | None
    acc_pct: float | None
    xh_deg: float | None
    duel_win_pct: float | None
    kd: float | None
    death_tag_pct: TagPct


class DonkReference(BaseModel):
    ttd_ms: float | None
    acc_pct: float | None
    xh_deg: float | None
    duel_win_pct: float | None
    kd: float | None
    death_tag_pct: TagPct


class Progress(BaseModel):
    player: str
    matches: list[ProgressRow]
    donk: DonkReference | None


class GroupMechanics(BaseModel):
    group: Group
    engaged: int
    n_xh: int
    xh_med_deg: float | None
    xh_p75_deg: float | None
    pct_xh_lt5: float | None
    n_ttd: int
    ttd_med_ms: float | None
    n_tts: int
    tts_med_ms: float | None
    speed_shot_med: float | None
    n_acc: int
    pct_acc_speed: float | None
    pct_edge: float | None
    pct_duel_win: float | None


class GroupDeathRates(BaseModel):
    group: Group
    deaths: int = Field(description="deaths by enemies")
    priority_mean: float | None
    pct: TagPct


class Benchmark(BaseModel):
    maps: list[str]
    mechanics: list[GroupMechanics]
    death_rates: list[GroupDeathRates]


class EloPoint(BaseModel):
    at: str
    elo: int | None
    level: int | None


class FaceitMatch(BaseModel):
    model_config = ConfigDict(extra="ignore")
    match_id: str
    started_at: str | None
    finished_at: str | None = None
    faceit_url: str | None


class Faceit(BaseModel):
    configured: bool = Field(description="a FACEIT_API_KEY is set, so Sync FACEIT can run")
    elo: list[EloPoint]
    missing_demos: list[FaceitMatch] = Field(description="FACEIT matches of the last 30 days without a demo here")


# --- Ingest, jobs, coach requests ------------------------------------------------------------

JobStatus = Literal["queued", "running", "done", "failed"]


class JobInfo(BaseModel):
    id: str
    kind: Literal["ingest", "analyze", "import", "faceit_sync"]
    label: str = Field(description="ingest: the demo file name; analyze: the demo id")
    demo_id: str | None = Field(None, description="ingest and analyze jobs: the demo's id (its review is /match/<demo_id>)")
    status: JobStatus
    created_at: str
    started_at: str | None
    finished_at: str | None
    message: str | None = Field(description="short result, or why it failed (raw tool output)")
    log: list[str] = Field(description="last lines of output (raw tool output)")


class PendingDemo(BaseModel):
    demo_id: str
    step: Literal["parse", "analyze"] = Field(
        description="parse: a demo file to ingest; analyze: a parsed demo whose analysis is out of date, "
                    "redone from the stored tables (no demo file needed)")
    name: str = Field(description="the demo file name (analyze: as it was when parsed)")
    path: str | None = Field(description="parse: relative to the project folder, e.g. demos/pro/x.dem; analyze: null")
    size_bytes: int | None = Field(description="parse: the file size; analyze: null")
    source: Literal["faceit", "pro"]
    map: str | None = Field(None, description="analyze: the map without de_; parse: null (known after parsing)")
    queued: bool = Field(description="an ingest or analyze job for it is queued or running")


class IngestRequest(BaseModel):
    demo_ids: list[str] | None = Field(None, description="from /api/demos/pending; null = all pending demos")


class UploadSkipped(BaseModel):
    name: str
    reason: Literal["bad_name", "exists", "too_large", "already_analyzed"] = Field(
        description="already_analyzed: the demo (or every map of the archive) is analyzed; its file was deleted on purpose")


class UploadResult(BaseModel):
    saved: list[str]
    skipped: list[UploadSkipped]
    jobs: list[JobInfo]


class CoachRequest(BaseModel):
    confirm: bool = Field(description="must be true: the user confirmed the cost (paid Claude API call)")
    force: bool = Field(False, description="replace an existing review (paid again)")


# --- References (Phase 7 G5, references_match.py) --------------------------------------------

RefLevel = Literal["L1", "L2", "L3"]
RefChoice = Literal["utility_first", "fall_back", "solo_peek", "team_peek", "hold", "advance", "rotate"]


class ReferenceTextItem(BaseModel):
    """A text as a stable key + params; the words are in the frontend locale namespace `review`."""
    key: str
    params: dict[str, int | str]
    hindsight: bool = Field(description="a fact the player did not have at that moment (shown apart)")


class RefSituation(BaseModel):
    """The player's snapshot at the decision point: only what the player knew (snapshots.py)."""
    side: Side
    place: str | None = Field(description="map callout (nav place name) at the player's position")
    x: float
    y: float
    z: float
    speed: float = Field(description="horizontal speed, u/s")
    clock: float = Field(description="seconds since freeze end")
    bomb_planted: bool
    since_plant: float | None
    alive_own: int
    alive_enemy: int
    team_equip: float | None = Field(description="own team's mean equipment value at freeze end ($)")
    util_he: int
    util_flash: int
    util_smoke: int
    util_fire: int
    mates_near: int
    enemies_known: int = Field(description="alive enemies on the team radar (RADAR_MEMORY_SECONDS)")
    known_enemy_dist: float | None = Field(description="distance to the nearest known enemy's last known spot")
    since_contact: float | None = Field(description="seconds since the player's own last contact; null = none yet")


class RefOwnChoice(BaseModel):
    """What the player did from the decision point, read with the same rules as the candidates."""
    choice: RefChoice
    wp_t0: float = Field(description="team win probability at the decision point")
    wp_delta: float = Field(description="change over OUTCOME_HORIZON_SECONDS")
    survived: bool
    kill: bool
    damage: int
    round_won: bool
    contact_tick: int | None = Field(description="first contact in the choice window (spotted flag)")
    displacement: float | None
    thrown: bool
    ref_change: float | None = Field(description="change of the distance to the contact point (u)")
    speed_at_contact: float | None
    mate_contact: bool | None
    mate_close: bool | None


class RefChoiceRow(BaseModel):
    """One choice among the similar cases with contact."""
    choice: RefChoice
    n: int
    share: float
    wp_delta: float = Field(description="mean win probability change")
    ci_lo: float = Field(description="bootstrap interval of the mean (REF_CI)")
    ci_hi: float
    survived: float
    kill: float
    round_won: float
    n_donk: int
    few_cases: bool = Field(description="n < REF_MIN_PER_CHOICE: shown, never suggested")


class RefAvoidance(BaseModel):
    """Similar spots with or without a fight in the choice window (context, never a suggestion)."""
    n: int
    n_avoided: int
    share: float | None
    wp_delta: float | None
    survived: float | None
    wp_delta_contact: float | None
    survived_contact: float | None


class RefSuggestion(BaseModel):
    status: Literal["suggest", "no_clear", "not_enough"]
    n: int
    best: RefChoice | None
    against: Literal["own", "others"] | None = Field(description="compared with the player's choice or all others")
    diff: float | None = Field(description="mean wp_delta of best minus the comparison group")
    diff_ci: list[float] | None = Field(description="[lo, hi] bootstrap interval of diff")


class RefExample(BaseModel):
    """A candidate of the suggested choice that went well: play it as a ghost from its decision tick."""
    demo_id: str
    round: int
    tick: int = Field(description="the candidate's decision tick (its snapshot)")
    steamid: str
    is_donk: bool
    source: str
    map: str
    distance: float
    wp_delta: float
    choice: RefChoice
    replay_player: str | None = Field(description="target player whose view opens that demo's replay")


class DeathReference(BaseModel):
    """A death's reference result in short (G9b death summary; full case: GET /api/references)."""
    status: Literal["suggest", "no_clear", "not_enough"]
    level: RefLevel
    n: int = Field(description="similar cases with contact")
    n_donk: int
    own_choice: RefChoice
    best: RefChoice | None
    against: Literal["own", "others"] | None
    diff: float | None = Field(description="mean wp_delta of best minus the comparison group")
    decision_tick: int = Field(description="the player's decision point: replay link and ghost sync")
    map: str = Field(description="map of the match, without de_ (an example of another map has no ghost)")
    examples: list[RefExample]
    text: list[ReferenceTextItem] = Field(description="one line: what usually worked, or why there is no suggestion")


class RefHindsight(BaseModel):
    enemies_alive: int
    unknown_enemies: int = Field(description="alive enemies not on the team radar at the decision point")
    unknown_near: int
    killer_known: bool | None = Field(description="the killer was on the team radar (known to the player)")
    killer_last_seen_s: float | None


class RefCase(BaseModel):
    """One death of the player with its reference result (references.py, references_match.py)."""
    round: int
    death_tick: int
    moment_idx: int | None = Field(description="the death moment of G3 in this round")
    label: MomentLabel | None
    wp_before: float | None
    wp_after: float | None
    wp_lost: float | None
    tags: list[str] = Field(description="death tags")
    killer_steamid: str | None
    contact_tick: int
    decision_tick: int
    decision_rule: Literal["still", "fallback", "earliest"]
    lead_s: float = Field(description="seconds from the decision point to the contact")
    situation: RefSituation
    own: RefOwnChoice
    level: RefLevel = Field(description="L1 / L2 same map, L3 any map without position")
    n: int = Field(description="similar cases with contact")
    n_donk: int
    n_pool: int = Field(description="similar safe moments with or without contact (avoidance line)")
    median_distance: float | None
    choices: list[RefChoiceRow]
    avoidance: RefAvoidance
    suggestion: RefSuggestion
    examples: list[RefExample]
    hindsight: RefHindsight
    items: list[ReferenceTextItem]
    short: DeathReference = Field(description="the same result in short, as the deaths of GET /api/matches/{id} "
                                              "carry it (G9b): the Review match page fills its death cards with it")
    seconds: float = Field(description="build time of this case")


class MatchReferences(BaseModel):
    demo_id: str
    player: str
    map: str
    references_version: int
    n_ref_demos: int = Field(description="reference demos searched (own demo excluded)")
    seconds: float = Field(description="build time of the match")
    cases: list[RefCase] = Field(description="every death by an enemy, in round order; empty for the reference player")


# --- Phase 7 G8: optional AI (settings.py, review_ai.py) -------------------------------------

class AiSettingsBody(BaseModel):
    mode: AiMode = Field(description="off ($0, default), match_summary, or round_on_demand (also allows the summary)")
    model: AiModel


class AiSettingsState(AiSettingsBody):
    modes: list[AiMode]
    models: list[AiModel]
    available: bool = Field(description="an Anthropic API key is configured (LLM_API_KEY)")


class AiEstimate(BaseModel):
    input_tokens: int
    output_tokens: int = Field(description="assumed, adaptive thinking included")
    usd: float = Field(description="rough price of one call, shown before asking for confirmation")
    method: Literal["chars"] = Field(description="input tokens from the character count; no API call")


class _AiResultMeta(BaseModel):
    passed: bool = Field(description="false: the result failed the number/reference check after the retries")
    problems: list[str] = Field(description="what the last check found (empty when passed)")
    model: str
    fallback_models: list[str] = Field(description="models that served instead of `model` (server-side fallback)")
    attempts: int
    input_tokens: int
    output_tokens: int
    created_at: str
    stale: bool = Field(description="made with an older prompt version, or the Game Review data changed since")
    lang: str
    via: Literal["direct", "batch"]


class AiSummaryResult(_AiResultMeta):
    result: MatchReview


class AiRoundResult(_AiResultMeta):
    result: RoundExplanation


class _AiStateBase(BaseModel):
    mode: AiMode
    allowed: bool = Field(description="the AI mode allows this kind of call")
    available: bool = Field(description="an Anthropic API key is configured (LLM_API_KEY)")
    model: str
    estimate: AiEstimate


class AiSummaryState(_AiStateBase):
    result: AiSummaryResult | None


class AiRoundState(_AiStateBase):
    round: int
    result: AiRoundResult | None


class AiRequest(BaseModel):
    confirm: bool = Field(description="must be true: the user confirmed the estimated cost (paid Claude API call)")
    force: bool = Field(False, description="replace an existing result (paid again)")


# --- Phase 8 8.3: storage (rawfiles.py, settings.py storage section) --------------------------

class RawGroup(BaseModel):
    count: int = Field(description="demos (one demo may have a .dem and a .dem.zst)")
    bytes: int


class RawDemo(BaseModel):
    demo_id: str
    name: str = Field(description="the largest raw file of the demo")
    source: Literal["faceit", "pro"]
    bytes: int = Field(description="every raw file of the demo: .dem, .dem.zst, leftover .part")


class ArchiveInfo(BaseModel):
    name: str
    bytes: int
    members: int = Field(description="demos in the archive (demos/pro/archives/index.json)")
    releasable: bool = Field(description="every member is analyzed: the archive goes with the next release")


class Origin(BaseModel):
    kind: Literal["faceit", "hltv_archive", "file"]
    match_id: str | None = Field(None, description="faceit: the FACEIT match id (its match room has the demo for ~60 days)")
    archive: str | None = Field(None, description="hltv_archive: the HLTV .rar the demo came from")
    name: str | None = Field(None, description="file: the demo file name")


class NeedsDemo(BaseModel):
    demo_id: str
    name: str = Field(description="the demo file name when it was parsed")
    source: Literal["faceit", "pro"]
    map: str = Field(description="without de_")
    parse_version: int | None
    usable: bool = Field(description="false: parse tables older than MIN_PARSE_VERSION, left out until parsed again")
    origin: Origin | None = Field(description="where to get the demo again; null for demos deleted before 8.2")
    raw_deleted_at: str | None


class StorageState(BaseModel):
    delete_raw: bool = Field(description="raw demo files are deleted after a successful analysis (setting)")
    releasable: RawGroup = Field(description="raw files of analyzed demos: safe to delete")
    releasable_demos: list[RawDemo] = Field(description="the demos in `releasable`, largest first")
    kept: RawGroup = Field(description="raw files of demos not (fully) analyzed yet: never deleted")
    archives: list[ArchiveInfo] = Field(description="HLTV .rar archives in demos/pro/archives/")
    release_bytes: int = Field(description="what a release frees now: releasable demos + releasable archives")
    parsed_bytes: int = Field(description="data/parsed/: the analysis results that are kept")
    needs_demo: list[NeedsDemo] = Field(
        description="parsed with an older PARSE_VERSION and no raw file left: newer parse details need the demo again")


class ReleaseRequest(BaseModel):
    confirm: bool = Field(description="must be true: the user confirmed (deleting cannot be undone)")
    demo_ids: list[str] | None = Field(None, description="null = every analyzed demo with raw files")


class ReleasedItem(BaseModel):
    demo_id: str | None = Field(description="null for an archive")
    archive: str | None = Field(description="the .rar name, for an archive")
    files: list[str]
    bytes: int


class ReleaseResult(BaseModel):
    released: list[ReleasedItem]
    bytes: int = Field(description="freed in total")
    storage: StorageState


class StorageSettingsBody(BaseModel):
    delete_raw: bool
