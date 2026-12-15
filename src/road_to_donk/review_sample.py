"""Markdown sample of the G7 review texts on one real jkowi match, in English and Indonesian.

`uv run python -m road_to_donk.review_sample` -> output/review_text_sample.md, so the texts can be
read as they will sound. Rounds are picked to cover the cases (a blunder, a great play, a won round
with flagged moments, a lost round without a clear error, a round without contact); with references,
the G5 pipeline (references_spike) runs for the costliest deaths in those rounds (Mirage only:
references are built for the spike map so far). No player nicknames: "you" and "donk" only.
"""

from __future__ import annotations

from pathlib import Path

import polars as pl

from road_to_donk import moments, review_text as rt, store, winprob
from road_to_donk.config import OUTPUT_DIR, PLAYERS

PLAYER = "jkowi"
REF_MAP = "mirage"  # references_spike works on one map at a time
MAX_REF_CASES = 3


def pick_demo(player: str = PLAYER) -> dict | None:
    """The first FACEIT demo of the player on REF_MAP (by demo_id), else the first one at all."""
    metas = sorted((m for m in store.all_metas() if player in moments.demo_players(m) and m["source"] == "faceit"),
                   key=lambda m: m["demo_id"])
    on_map = [m for m in metas if m["map_name"].removeprefix("de_") == REF_MAP]
    return (on_map or metas or [None])[0]


def round_info(demo_id: str) -> dict[int, dict]:
    """Per round: winner team_num and the buy class of each side."""
    d = store.demo_dir(demo_id)
    rounds = pl.read_parquet(d / "rounds.parquet", columns=["round_num", "winner"])
    eco = pl.read_parquet(d / "economy.parquet") if (d / "economy.parquet").exists() else pl.DataFrame()
    buys = {r["round_num"]: r for r in winprob.team_buys(eco).iter_rows(named=True)}
    return {int(r): {"winner": w, "buy_CT": buys.get(r, {}).get("buy_ct"), "buy_T": buys.get(r, {}).get("buy_t")}
            for r, w in rounds.iter_rows()}


def _won(info: dict, side: str | None) -> bool | None:
    if side is None or info.get("winner") not in (2, 3):
        return None
    return info["winner"] == (3 if side == "CT" else 2)


def pick_rounds(m: pl.DataFrame, info: dict[int, dict]) -> list[int]:
    """Rounds that cover the main cases, in round order."""
    by_round = {rn: g for (rn,), g in m.group_by(["round_num"])}

    def labels(g):
        return set(g.filter("evaluated")["label"].to_list())

    def won(rn, g):
        return _won(info.get(rn, {}), g["side"][0])

    wants = [
        lambda rn, g: "blunder" in labels(g),
        lambda rn, g: "great" in labels(g),
        lambda rn, g: won(rn, g) and labels(g) & set(rt.FLAGGED),
        lambda rn, g: won(rn, g) is False and "mistake" in labels(g),
        lambda rn, g: won(rn, g) is False and labels(g) and not labels(g) & set(rt.FLAGGED),
        lambda rn, g: "no_contact" in g["type"].to_list(),
    ]
    picked: list[int] = []
    for want in wants:
        for rn in sorted(by_round):
            if rn not in picked and want(rn, by_round[rn]):
                picked.append(rn)
                break
    return sorted(picked)


def _table(items: list[dict]) -> list[str]:
    en, id_ = rt.render_lines(items, "en"), rt.render_lines(items, "id")
    rows = ["| key | English | Bahasa Indonesia |", "|---|---|---|"]
    rows += [f"| `{i['key']}` | {a} | {b} |" for i, a, b in zip(items, en, id_)]
    return rows


def _clock(s) -> str:
    mm, ss = divmod(int(max(s or 0, 0)), 60)
    return f"{mm}:{ss:02d}"


def reference_results(meta: dict, deaths: list[dict], log=print) -> dict[int, dict]:
    """references_spike.run_case for the given death moments (keyed by death tick)."""
    from road_to_donk import references as ref
    from road_to_donk import references_spike as sp
    from road_to_donk import snapshots

    table = winprob.load_table()
    metas = [m for m in store.all_metas() if m["map_name"] == meta["map_name"]]
    refs = [m for m in metas if PLAYER not in m.get("players_done", [])
            and (m["source"] == "pro" or "donk" in m.get("players_done", []))]
    log(f"loading {len(refs)} reference demos on {meta['map_name']} ...")
    snaps = pl.concat([snapshots.load_snapshots(m["demo_id"]) for m in refs], how="vertical_relaxed")
    data = {m["demo_id"]: sp.load_demo(m, table) for m in [*refs, meta]}
    pool = ref.Pool(sp.with_contact(ref.safe(snaps), data))
    cases = sp.player_cases(meta, PLAYER, table)
    own_snaps = snapshots.load_snapshots(meta["demo_id"])
    out = {}
    for d in deaths:
        c = cases.filter(pl.col("death_tick") == d["tick"])
        if c.height:
            r = sp.run_case(c.row(0, named=True), own_snaps, data[meta["demo_id"]], pool, data, PLAYERS[PLAYER].steamid)
            if r:
                out[d["tick"]] = r
    return out


def write_sample(demo_id: str | None = None, out: Path = OUTPUT_DIR / "review_text_sample.md",
                 with_references: bool = True, log=print) -> Path:
    meta = store.read_meta(demo_id) if demo_id else pick_demo()
    if meta is None:
        raise FileNotFoundError(f"no ingested {PLAYER} demo")
    m = moments.load_moments(meta["demo_id"], PLAYER)
    info = round_info(meta["demo_id"])
    rounds = pick_rounds(m, info)
    chosen = m.filter(pl.col("round_num").is_in(rounds)).sort("round_num", "moment_idx")
    costly = (chosen.filter((pl.col("type") == "death") & pl.col("label").is_in(["blunder", "mistake"]))
              .sort("wp_lost", descending=True, nulls_last=True).head(MAX_REF_CASES).to_dicts())
    refs = {}
    if with_references and meta["map_name"].removeprefix("de_") == REF_MAP and costly:
        refs = reference_results(meta, costly, log)

    lines = [
        "# Review text sample (G7)",
        "",
        f"_Generated by `uv run python -m road_to_donk.review_sample` from {PLAYER}'s FACEIT match "
        f"`{meta['demo_id']}` ({meta['map_name'].removeprefix('de_')}). Texts: `web/src/locales/review/`; keys and "
        "params: `review_text.py`. Every number comes from the params; win probability is rounded to 5%._",
        "",
        "Hindsight lines (prefixed *Hindsight*) are facts you did not have at that moment; the app shows them apart.",
        "",
    ]
    for rn in rounds:
        g = chosen.filter(pl.col("round_num") == rn)
        side = g["side"][0]
        ri = info.get(rn, {})
        card = rt.round_items(round_num=rn, side=side or "CT", buy=ri.get(f"buy_{side}"), won=_won(ri, side),
                              moments=g.to_dicts())
        lines += [f"## Round {rn}", "", "**Round card**", "", *_table(card), ""]
        for row in g.iter_rows(named=True):
            if row["type"] == "grenade":
                continue
            label = f" · {row['label']}" if row["evaluated"] else ""
            lines += [f"### {_clock(row['clock_s'])} · {row['type']}{label}", "", *_table(rt.moment_items(row)), ""]
            r = refs.get(row["tick"]) if row["type"] == "death" else None
            if r:
                lines += ["**Similar situations (G5)**", "", *_table(rt.reference_items_from_case(r)), ""]
    if with_references and not refs:
        lines += ["_No reference block: references run on Mirage deaths labelled mistake/blunder only._", ""]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    log(f"{out} written ({len(rounds)} rounds, {len(refs)} reference blocks)")
    return out


if __name__ == "__main__":
    write_sample()
