"""Entry point: `road-to-donk import|ingest|analyze|report|list|coach|ai|ghost|winprob|snapshots|moments|references|dashboard|install-shortcut`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import polars as pl

from road_to_donk.config import DEMOS_DIR, PLAYERS, SOURCES


def _import(args) -> int:
    from road_to_donk import importer

    created = importer.import_new(Path(args.inbox))
    print(f"{len(created)} demo baru dari arsip; lanjut ingest semua demo yang belum diproses")
    args.demos, args.player, args.source, args.force = [], None, None, False
    return _ingest(args)


def _ingest(args) -> int:
    from road_to_donk import pipeline, rawfiles
    from road_to_donk.parse import demo_id_from_path

    paths = [Path(p) for p in args.demos] or pipeline.discover(DEMOS_DIR)
    players = [args.player] if args.player else None
    failed = 0
    for p in paths:
        try:
            demo_id = demo_id_from_path(p)
            was_done = rawfiles.already_analyzed(demo_id)
            print(pipeline.ingest(p, players=players, source=args.source, force=args.force), flush=True)
            if not was_done:  # only demos this run processed; older ones: the Storage section's release
                rawfiles.after_ingest(demo_id, keep_raw=getattr(args, "keep_raw", False))
        except Exception as e:  # lanjut ke demo lain, laporkan di akhir
            failed += 1
            print(f"GAGAL {p}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
    if not args.demos:  # everything: also the parsed demos whose file is gone and whose analysis is old
        failed += _analyze_all(_stale_analyses(), players, force=False)
    return _finish(failed)


def _stale_analyses() -> list[str]:
    from road_to_donk import store

    return [m["demo_id"] for m in store.all_metas() if store.needs_analysis(m) and store.can_analyze(m)]


def _analyze_all(demo_ids: list[str], players: list[str] | None, force: bool) -> int:
    from road_to_donk import pipeline

    failed = 0
    for demo_id in demo_ids:
        try:
            print(pipeline.analyze(demo_id, players=players, force=force), flush=True)
        except Exception as e:  # go on with the next demo, report at the end
            failed += 1
            print(f"GAGAL {demo_id}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
    return failed


def _analyze(args) -> int:
    """Phase 8: redo the analysis from the stored parse tables (no demo file needed)."""
    ids = args.demo or _stale_analyses()
    if not ids:
        print("every analysis is current (ANALYSIS_VERSION); nothing to do")
        return 0
    failed = _analyze_all(ids, [args.player] if args.player else None, force=args.force)
    return _finish(failed)


def _finish(failed: int) -> int:
    from road_to_donk import store

    E, _ = store.rebuild_combined()
    print(f"data/engagements.parquet: {E.height} engagement dari "
          f"{E['demo_id'].n_unique() if E.height else 0} demo")
    print("review match terbaru: uv run road-to-donk report --match latest")
    return 1 if failed else 0


def _report(args) -> int:
    pl.Config.set_tbl_cols(20)
    pl.Config.set_tbl_width_chars(200)
    if args.match:
        from road_to_donk.match_report import build_match_report

        if args.match == "all":
            from road_to_donk import store

            ids = store.load_matches().filter(pl.col("player") == args.player).sort("match_no")["demo_id"]
            for demo_id in ids:
                print(f"{build_match_report(demo_id, player=args.player)} dibuat")
        else:
            print(f"{build_match_report(args.match, player=args.player)} dibuat")
        return 0
    from road_to_donk.benchmark import Filters
    from road_to_donk.report import build_report

    tabs = build_report(filters=Filters(map=args.map, weapon=args.weapon, appear=args.appear))
    print(tabs["overview"])
    print(tabs["mechanics_per_group"])
    print(tabs["death_tags"])
    print(f"{tabs['_path']} diperbarui")
    return 0


def _list(args) -> int:
    from road_to_donk import store

    rows = [
        {"demo_id": m["demo_id"], "source": m["source"], "map": m["map_name"].removeprefix("de_"),
         "targets": ",".join(m["targets"]), "done": ",".join(m.get("players_done", [])),
         "parse": store.parse_version(m), "analysis": store.analysis_version(m), "current": store.is_current(m)}
        for m in store.all_metas()
    ]
    pl.Config.set_tbl_rows(100)
    print(pl.DataFrame(rows) if rows else "belum ada demo yang diproses")
    return 0


def _coach(args) -> int:
    from road_to_donk import coach, store

    if args.show_input:
        print(coach.coach_input_json(args.match, player=args.player))
        return 0
    if args.match == "all":
        ids = store.load_matches().filter(pl.col("player") == args.player).sort("match_no")["demo_id"].to_list()
    else:
        ids = [args.match]
    failed = 0
    for demo_id in ids:
        out = coach.review(demo_id, player=args.player, force=args.force,
                           model=args.model or coach.COACH_MODEL, lang=args.lang)
        path = coach.write_md(out)
        tok = sum(a["output_tokens"] for a in out["attempts"])
        how = "dari cache" if out["cached"] else f"{len(out['attempts'])} percobaan, {tok} token output"
        status = "lolos cek" if out["passed"] else "TIDAK LOLOS cek (lihat peringatan di file)"
        failed += not out["passed"]
        print(f"{path}: {status}, {out['model']}, {how}")
    return 1 if failed else 0


def _ai(args) -> int:
    """Phase 7 G8: AI match summary / round explanation (paid). Without --yes only the estimate is printed."""
    import json

    from road_to_donk import review_ai, settings, store
    from road_to_donk.match_report import resolve_demo

    if args.ai_cmd == "collect":
        ids = args.batch_ids or review_ai.pending_batches()
        if not ids:
            print("no pending batches")
        for bid in ids:
            r = review_ai.collect_batch(bid)
            print(f"{bid}: {r['status']}, {len(r['saved'])} saved"
                  + (f", retry batch {r['retry_batch']}" if r["retry_batch"] else "")
                  + "".join(f"\n  {e}" for e in r["errors"]))
        return 0

    model = args.model or settings.load_ai().model
    if args.match == "all":
        demo_ids = store.load_matches().filter(pl.col("player") == args.player).sort("match_no")["demo_id"].to_list()
    else:
        demo_ids = [resolve_demo(args.match, args.player)]
    kind = "match" if args.ai_cmd == "summary" else "round"
    rn = args.round if kind == "round" else None
    jobs = []
    for demo_id in demo_ids:
        inp = (review_ai.match_input(demo_id, args.player, args.lang) if kind == "match"
               else review_ai.round_input(demo_id, rn, args.player, args.lang))
        if args.show_input:
            print(json.dumps(inp, ensure_ascii=False, indent=1))
            continue
        cached = review_ai.load_cached(demo_id, kind, model, args.lang, rn)
        if cached and not args.force:
            print(f"{demo_id}: cached ({'passed' if cached['passed'] else 'NOT passed'}), nothing to pay")
            continue
        jobs.append({"demo_id": demo_id, "player": args.player, "input": inp})
    if args.show_input or not jobs:
        return 0
    batch = kind == "match" and args.batch
    est = [review_ai.estimate(kind, j["input"], model, batch=batch) for j in jobs]
    print(f"{len(jobs)} paid call(s) with {model}{' (Message Batches API, half price, not instant)' if batch else ''}: "
          f"~{sum(e['input_tokens'] for e in est):,} input tokens, ~{sum(e['output_tokens'] for e in est):,} output "
          f"tokens, ~${sum(e['usd'] for e in est):.3f} (estimate from characters)")
    if not args.yes:
        print("nothing sent: add --yes to make the paid call(s)")
        return 0
    if batch:
        print(f"batch {review_ai.submit_batch(jobs, model)} submitted; later: road-to-donk ai collect")
        return 0
    failed = 0
    for j in jobs:
        out = review_ai.generate(kind, j["input"], j["demo_id"], player=args.player, model=model, force=args.force)
        failed += not out["passed"]
        status = "passed the check" if out["passed"] else "did NOT pass the check: " + "; ".join(out["problems"])
        print(f"{j['demo_id']}: {status}, {len(out['attempts'])} attempt(s)")
    return 1 if failed else 0


def _ghost(args) -> int:
    from road_to_donk import ghost
    from road_to_donk.match_report import resolve_demo

    pl.Config.set_tbl_rows(50)
    if args.match == "all":
        print(ghost.summary_by_map(ghost.ghost_table(args.player, k=args.k)))
        return 0
    demo_id = resolve_demo(args.match, args.player)
    print(f"{ghost.write_report(demo_id, player=args.player, k=args.k)} dibuat")
    return 0


def _winprob(args) -> int:
    """Rebuild the win probability table and write the validation report (output/winprob.md)."""
    from road_to_donk import winprob

    md = winprob.write_report(check_alive=not args.no_alive_check)
    print(f"{winprob.WINPROB_PATH} rebuilt (WINPROB_VERSION {winprob.WINPROB_VERSION}); {md} written")
    return 0


def _snapshots(args) -> int:
    """Build the snapshot cache (Phase 7 G1) for every ingested demo, or one demo."""
    from road_to_donk import snapshots

    if args.demo:
        df = snapshots.build_for_demo(args.demo)
        print(f"{args.demo}: {df.height} rows")
        return 0
    stats = snapshots.build_all(force=args.force)
    rows = sum(s["rows"] for s in stats)
    mb = sum(s["bytes"] for s in stats) / 1e6
    print(f"{len(stats)} demo built, {rows} rows, {mb:.1f} MB" if stats else "all snapshots up to date")
    return 0


def _moments(args) -> int:
    """Build the moments cache (Phase 7 G3) and print label counts, or write output/moments_check.md."""
    from road_to_donk import moments, store

    if args.check:
        print(f"{moments.write_check()} written")
        return 0
    ids = None
    if args.demo:
        ids = [m["demo_id"] for m in store.all_metas() if m["demo_id"].startswith(args.demo)]
        if len(ids) != 1:
            print(f"demo '{args.demo}' not found or ambiguous: {ids}", file=sys.stderr)
            return 1
    stats = moments.build_all(force=args.force or bool(ids), demo_ids=ids)
    print(f"{len(stats)} built" if stats else "all moments up to date")
    m = moments.load_all() if ids is None else pl.concat(
        [moments.load_moments(ids[0], p) for p in moments.demo_players(store.read_meta(ids[0]))], how="diagonal_relaxed")
    if m.height:
        pl.Config.set_tbl_rows(50)
        print(m.filter("evaluated").group_by("player", "source", "label").len()
              .pivot("label", index=["player", "source"], values="len").fill_null(0)
              .select("player", "source", *[c for c in moments.LABELS if c in m["label"].unique().to_list()]))
    return 0


def _references(args) -> int:
    """G5 references per match (cache), or with --spike the manual check sheet of one map (output/g5_spike.md)."""
    if args.spike:
        from road_to_donk import references_spike

        references_spike.run_spike(args.spike, n_cases=args.cases, n_sample=args.sample)
        return 0
    from road_to_donk import references_match

    stats = references_match.build_all(force=args.force, demo_ids=args.demo or None)
    if stats:
        print(references_match.summary_table(stats))
    return 0


def _preaim(args) -> int:
    """G6: donk's pre-aim table, per-engagement donk_cover, benchmark report (output/preaim.md)."""
    from road_to_donk import preaim_report

    print(f"written: {preaim_report.write_report()}")
    return 0


def _dashboard(args) -> int:
    """The local web app: FastAPI serving the API and the React frontend (built into api/static)."""
    import threading
    import webbrowser

    import uvicorn

    from road_to_donk.api.app import create_app

    from road_to_donk.api.activity import watch_idle
    from road_to_donk.api.app import jobs_busy

    url = f"http://127.0.0.1:{args.port}"
    print(f"road-to-donk: {url}  (API docs: /api/docs, Ctrl+C to stop)", flush=True)
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, args=[url]).start()  # once the server is listening
    server: uvicorn.Server | None = None

    def request_exit() -> None:
        if server is not None:
            server.should_exit = True

    app = create_app(request_exit=request_exit)
    # Always 127.0.0.1: reachable from this computer only, never from the local network
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=args.port, log_level="warning"))
    stop = threading.Event()
    if args.idle_exit:
        def exit_idle() -> None:
            print(f"no page open and no job for {args.idle_exit} s: stopping", flush=True)
            request_exit()

        threading.Thread(target=watch_idle, name="idle-exit", daemon=True,
                         args=(app.state.activity, args.idle_exit, lambda: jobs_busy(app.state.jobs), exit_idle, stop)
                         ).start()
    try:
        server.run()
    finally:
        stop.set()
    return 0


def _install_shortcut(args) -> int:
    from road_to_donk import launcher

    for lnk in launcher.install_shortcuts([Path(d) for d in args.dir] if args.dir else None):
        print(f"written: {lnk}")
    return 0


def main(argv: list[str] | None = None) -> int:
    # Konsol Windows default cp1252 tidak bisa mencetak tabel polars / nama pemain unicode
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap =argparse.ArgumentParser(prog="road-to-donk", description="Analisis demo CS2: jkowi vs donk.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    pm = sub.add_parser("import", help="ekstrak arsip HLTV (.rar) di demos/ ke demos/pro/, lalu ingest semua demo baru")
    pm.add_argument("--inbox", default=str(DEMOS_DIR), help="folder yang dicek untuk .rar (default: demos/)")
    pm.set_defaults(fn=_import)

    pi = sub.add_parser("ingest", help="proses demo baru (default: semua di demos/, rekursif)")
    pi.add_argument("demos", nargs="*", help="file .dem atau .dem.zst")
    pi.add_argument("--player", choices=sorted(PLAYERS), help="default: semua pemain target di demo")
    pi.add_argument("--source", choices=SOURCES, help="default: dari header demo (server FACEIT atau bukan)")
    pi.add_argument("--force", action="store_true", help="proses ulang meski sudah ada")
    pi.add_argument("--keep-raw", action="store_true",
                    help="keep the demo files this run, even with storage.delete_raw on (rawfiles.py)")
    pi.set_defaults(fn=_ingest)

    pz = sub.add_parser("analyze", help="redo the analysis from the stored parse tables, no demo file needed "
                                        "(default: every demo whose analysis is older than ANALYSIS_VERSION)")
    pz.add_argument("--demo", action="append", help="demo_id; repeat for several")
    pz.add_argument("--player", choices=sorted(PLAYERS), help="default: every target player in the demo")
    pz.add_argument("--force", action="store_true", help="redo even a current analysis")
    pz.set_defaults(fn=_analyze)

    pr = sub.add_parser("report", help="buat ulang output/ dari data/, atau review satu match")
    pr.add_argument("--match", help="demo_id (boleh awalannya), 'latest', atau 'all': tulis output/match/<demo_id>.md")
    pr.add_argument("--player", default="jkowi", choices=sorted(PLAYERS), help="pemain untuk --match")
    pr.add_argument("--map", help="filter report gabungan, mis. mirage")
    pr.add_argument("--weapon", choices=["rifle", "sniper", "pistol", "smg", "heavy"], help="filter kelas senjata")
    pr.add_argument("--appear", choices=["crosshair", "edge"], help="filter appear_type")
    pr.set_defaults(fn=_report)
    pc = sub.add_parser("coach", help="review match oleh AI coach (Claude), tulis output/coach/<demo_id>.md")
    pc.add_argument("--match", default="latest", help="demo_id (boleh awalannya), 'latest' (default), atau 'all'")
    pc.add_argument("--player", default="jkowi", choices=sorted(PLAYERS))
    pc.add_argument("--force", action="store_true", help="buat ulang meski sudah ada di cache (berbayar)")
    pc.add_argument("--model", help="ganti model untuk run ini, mis. claude-sonnet-5-5")
    pc.add_argument("--lang", default="id", choices=["id", "en"], help="bahasa review (default id); tiap bahasa review sendiri")
    pc.add_argument("--show-input", action="store_true", help="cetak JSON input tanpa memanggil API")
    pc.set_defaults(fn=_coach)
    pa = sub.add_parser("ai", help="Phase 7 G8: AI match summary / round explanation on the Game Review (paid, --yes)")
    asub = pa.add_subparsers(dest="ai_cmd", required=True)
    for name, hlp in (("summary", "summary of a match"), ("round", "explanation of one round")):
        q = asub.add_parser(name, help=hlp)
        q.add_argument("--match", default="latest", help="demo_id (or a prefix), 'latest' (default)"
                       + (", or 'all'" if name == "summary" else ""))
        if name == "round":
            q.add_argument("--round", type=int, required=True)
        q.add_argument("--player", default="jkowi", choices=sorted(PLAYERS))
        q.add_argument("--lang", default="en", choices=["en", "id"], help="output language (default en)")
        q.add_argument("--model", help="default: the model in the AI settings")
        q.add_argument("--force", action="store_true", help="make it again even when cached (paid)")
        q.add_argument("--show-input", action="store_true", help="print the input JSON; no API call")
        q.add_argument("--yes", action="store_true", help="make the paid call(s); without it only the estimate is shown")
        if name == "summary":
            q.add_argument("--batch", action="store_true",
                           help="submit through the Message Batches API (half price, not instant); then `ai collect`")
    qc = asub.add_parser("collect", help="collect ended batches (default: every pending one)")
    qc.add_argument("batch_ids", nargs="*")
    pa.set_defaults(fn=_ai, round=None)
    pg = sub.add_parser("ghost", help="engagement donk paling mirip untuk tiap engagement: output/ghost/<demo_id>.md")
    pg.add_argument("--match", default="latest", help="demo_id (boleh awalannya), 'latest' (default), atau 'all' (ringkasan per map)")
    pg.add_argument("--player", default="jkowi", choices=sorted(PLAYERS))
    pg.add_argument("--k", type=int, default=3, help="jumlah engagement donk per engagement (default 3)")
    pg.set_defaults(fn=_ghost)
    pw = sub.add_parser("winprob", help="build the win probability table (data/models/winprob.parquet) "
                        "and its validation report (output/winprob.md)")
    pw.add_argument("--no-alive-check", action="store_true", help="skip comparing alive counts with ticks")
    pw.set_defaults(fn=_winprob)
    ps = sub.add_parser("snapshots", help="build the player-state snapshot cache (2 Hz) for every ingested demo")
    ps.add_argument("--demo", help="build only this demo_id")
    ps.add_argument("--force", action="store_true", help="rebuild even when the cache is current")
    ps.set_defaults(fn=_snapshots)
    pmo = sub.add_parser("moments", help="build the labelled moments per round (Phase 7 G3) for every ingested demo")
    pmo.add_argument("--demo", help="build only this demo_id (or a prefix of it)")
    pmo.add_argument("--force", action="store_true", help="rebuild even when the cache is current")
    pmo.add_argument("--check", action="store_true",
                     help="rebuild all and write the calibration report output/moments_check.md")
    pmo.set_defaults(fn=_moments)
    pf = sub.add_parser("references", help="G5: pro references for every death of the target players "
                        "(cache per match); --spike MAP writes the check sheet output/g5_spike.md")
    pf.add_argument("--demo", action="append", help="build only this demo_id (or a prefix of it); repeatable")
    pf.add_argument("--force", action="store_true", help="rebuild even when the cache is current")
    pf.add_argument("--spike", metavar="MAP", help="write the manual check sheet for one map (without de_, e.g. mirage)")
    pf.add_argument("--cases", type=int, default=20, help="cases of the player in the sheet (default 20)")
    pf.add_argument("--sample", type=int, default=20, help="random pro decision points in the sheet (default 20)")
    pf.set_defaults(fn=_references)
    pa = sub.add_parser("preaim", help="G6: donk's pre-aim map (data/models/preaim*.parquet), donk_cover per "
                        "engagement and the benchmark report (output/preaim.md)")
    pa.set_defaults(fn=_preaim)
    sub.add_parser("list", help="daftar demo yang sudah diproses").set_defaults(fn=_list)
    pd = sub.add_parser("dashboard", help="buka aplikasi web lokal (FastAPI + React) di http://127.0.0.1:8502")
    pd.add_argument("--port", type=int, default=8502)
    pd.add_argument("--no-browser", action="store_true", help="jangan buka browser otomatis")
    pd.add_argument("--idle-exit", type=int, metavar="SECONDS", default=0,
                    help="stop once no page has pinged and no job has run for this long (used by the launcher; "
                         "default 0: run until Ctrl+C)")
    pd.set_defaults(fn=_dashboard)
    psc = sub.add_parser("install-shortcut", help="create the Road to Donk shortcut on the Desktop and in the "
                         "Start Menu (starts the app without a terminal)")
    psc.add_argument("--dir", action="append", help="create it in this folder instead (repeatable)")
    psc.set_defaults(fn=_install_shortcut)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
