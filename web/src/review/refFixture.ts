// A G5 reference case for the tests (from a real Mirage death, ids replaced): a suggestion (hold, L1),
// few-case rows, the avoidance line, hindsight; example 2 is donk, example 3 is from another map.
import type { RefCase } from "./referenceModel";

export function makeCase(over: Partial<RefCase> = {}): RefCase {
  const c = ({
    "round": 9,
    "death_tick": 56313,
    "moment_idx": 2,
    "label": "mistake",
    "wp_before": 0.1436,
    "wp_after": 0.0303,
    "wp_lost": 0.1133,
    "tags": [
      "not_traded"
    ],
    "killer_steamid": "76561190000000009",
    "contact_tick": 56257,
    "decision_tick": 56099,
    "decision_rule": "fallback",
    "lead_s": 2.47,
    "situation": {
      "x": 26.1,
      "y": -1509.23,
      "z": -172.18,
      "speed": 114.4,
      "clock": 30.5,
      "since_plant": null,
      "alive_own": 5,
      "alive_enemy": 5,
      "team_equip": 2120.0,
      "util_he": 0,
      "util_flash": 0,
      "util_smoke": 0,
      "util_fire": 0,
      "mates_near": 1,
      "enemies_known": 0,
      "known_enemy_dist": null,
      "since_contact": null,
      "side": "T",
      "bomb_planted": false,
      "place": "BombsiteA"
    },
    "own": {
      "choice": "solo_peek",
      "wp_t0": 0.2544,
      "wp_delta": -0.2241,
      "survived": false,
      "kill": false,
      "damage": 16,
      "round_won": false,
      "contact_tick": 56268,
      "displacement": 270.5,
      "thrown": false,
      "ref_change": -234.2,
      "speed_at_contact": 103.2,
      "mate_contact": false,
      "mate_close": false
    },
    "level": "L1",
    "n": 30,
    "n_donk": 3,
    "n_pool": 77,
    "median_distance": 2.206,
    "choices": [
      {
        "choice": "team_peek",
        "n": 16,
        "share": 0.5333,
        "wp_delta": 0.0314,
        "ci_lo": -0.0715,
        "ci_hi": 0.1356,
        "survived": 0.5625,
        "kill": 0.1875,
        "round_won": 0.4375,
        "n_donk": 1,
        "few_cases": false
      },
      {
        "choice": "hold",
        "n": 7,
        "share": 0.2333,
        "wp_delta": 0.1979,
        "ci_lo": 0.076,
        "ci_hi": 0.3155,
        "survived": 0.5714,
        "kill": 0.1429,
        "round_won": 0.4286,
        "n_donk": 0,
        "few_cases": false
      },
      {
        "choice": "solo_peek",
        "n": 3,
        "share": 0.1,
        "wp_delta": -0.05,
        "ci_lo": -0.1613,
        "ci_hi": 0.0612,
        "survived": 0.3333,
        "kill": 0.3333,
        "round_won": 0.0,
        "n_donk": 1,
        "few_cases": true
      },
      {
        "choice": "rotate",
        "n": 3,
        "share": 0.1,
        "wp_delta": -0.1642,
        "ci_lo": -0.2869,
        "ci_hi": -0.0416,
        "survived": 0.0,
        "kill": 0.0,
        "round_won": 0.0,
        "n_donk": 1,
        "few_cases": true
      },
      {
        "choice": "fall_back",
        "n": 1,
        "share": 0.0333,
        "wp_delta": -0.1473,
        "ci_lo": -0.1473,
        "ci_hi": -0.1473,
        "survived": 0.0,
        "kill": 0.0,
        "round_won": 0.0,
        "n_donk": 0,
        "few_cases": true
      }
    ],
    "avoidance": {
      "n": 77,
      "n_avoided": 56,
      "share": 0.7273,
      "wp_delta": 0.0835,
      "survived": 0.9464,
      "wp_delta_contact": 0.0667,
      "survived_contact": 0.5238
    },
    "suggestion": {
      "status": "suggest",
      "n": 30,
      "best": "hold",
      "against": "others",
      "diff": 0.2104,
      "diff_ci": [
        0.0628,
        0.3578
      ]
    },
    "examples": [
      {
        "demo_id": "faceit1",
        "round": 2,
        "tick": 12767,
        "steamid": "76561190000000001",
        "is_donk": false,
        "source": "faceit",
        "map": "mirage",
        "distance": 1.342,
        "wp_delta": 0.2059,
        "choice": "hold",
        "replay_player": "donk"
      },
      {
        "demo_id": "pro-mirage-1",
        "round": 1,
        "tick": 3164,
        "steamid": "76561190000000002",
        "is_donk": true,
        "source": "pro",
        "map": "mirage",
        "distance": 1.696,
        "wp_delta": 0.2997,
        "choice": "hold",
        "replay_player": "donk"
      },
      {
        "demo_id": "faceit2",
        "round": 14,
        "tick": 83410,
        "steamid": "76561190000000003",
        "is_donk": false,
        "source": "faceit",
        "map": "nuke",
        "distance": 2.173,
        "wp_delta": 0.525,
        "choice": "hold",
        "replay_player": "donk"
      }
    ],
    "hindsight": {
      "enemies_alive": 5,
      "unknown_enemies": 5,
      "unknown_near": 3,
      "killer_known": false,
      "killer_last_seen_s": null
    },
    "items": [
      {
        "key": "ref.you_did",
        "params": {
          "choice": "solo_peek",
          "wp_before_pct": 25,
          "wp_after_pct": 5,
          "horizon_s": 10
        },
        "hindsight": false
      },
      {
        "key": "ref.similar",
        "params": {
          "n": 30,
          "n_donk": 3,
          "level": "L1"
        },
        "hindsight": false
      },
      {
        "key": "ref.choice_row.other",
        "params": {
          "choice": "team_peek",
          "share_pct": 53,
          "n": 16,
          "delta_pp": 3,
          "survived_pct": 56
        },
        "hindsight": false
      },
      {
        "key": "ref.choice_row.other",
        "params": {
          "choice": "hold",
          "share_pct": 23,
          "n": 7,
          "delta_pp": 20,
          "survived_pct": 57
        },
        "hindsight": false
      },
      {
        "key": "ref.choice_row.own_few",
        "params": {
          "choice": "solo_peek",
          "share_pct": 10,
          "n": 3,
          "delta_pp": -5,
          "survived_pct": 33
        },
        "hindsight": false
      },
      {
        "key": "ref.choice_row.other_few",
        "params": {
          "choice": "rotate",
          "share_pct": 10,
          "n": 3,
          "delta_pp": -16,
          "survived_pct": 0
        },
        "hindsight": false
      },
      {
        "key": "ref.choice_row.other_few",
        "params": {
          "choice": "fall_back",
          "share_pct": 3,
          "n": 1,
          "delta_pp": -15,
          "survived_pct": 0
        },
        "hindsight": false
      },
      {
        "key": "ref.suggest.vs_others",
        "params": {
          "best": "hold",
          "diff_pp": 21,
          "ci_lo_pp": 6,
          "ci_hi_pp": 36,
          "ci_pct": 90
        },
        "hindsight": false
      },
      {
        "key": "ref.avoidance.split",
        "params": {
          "avoided_pct": 73,
          "n": 77,
          "window_s": 4,
          "avoid_delta_pp": 8,
          "avoid_survived_pct": 95,
          "contact_delta_pp": 7,
          "contact_survived_pct": 52
        },
        "hindsight": false
      },
      {
        "key": "ref.caveat",
        "params": {},
        "hindsight": false
      },
      {
        "key": "hindsight.radar.none_known",
        "params": {
          "alive": 5
        },
        "hindsight": true
      },
      {
        "key": "hindsight.unknown_near",
        "params": {
          "near": 3,
          "radius_u": 1000
        },
        "hindsight": true
      },
      {
        "key": "hindsight.killer.never",
        "params": {},
        "hindsight": true
      }
    ],
    "seconds": 0.027
  } as Omit<RefCase, "short">);
  // the short result as death_cost.death_reference makes it (GET /api/references, `short`)
  const short: RefCase["short"] = {
    status: c.suggestion.status, level: c.level, n: c.n, n_donk: c.n_donk, own_choice: c.own.choice,
    best: c.suggestion.best, against: c.suggestion.against, diff: c.suggestion.diff, decision_tick: c.decision_tick,
    map: "mirage", examples: c.examples,
    text: [{ key: "ref.short.suggest_others", params: { best: "hold", diff_pp: 21, n: 30, level: "L1" }, hindsight: false }],
  };
  return { ...c, short, ...over };
}
