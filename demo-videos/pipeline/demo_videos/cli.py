"""The `demo-videos` command."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import __version__, paths
from .manifest import Issue, check_video_file, discover
from .shared import load_pronunciations


def strict(issues: list[Issue]) -> list[Issue]:
    """`validate --strict` (final checks): every Revision 3 rule warning (demo_videos.rules) is
    an error. Other warnings stay warnings."""
    from .rules import STRICT_RULES

    return [Issue("error", i.where, f"{i.message} [--strict]", i.rule)
            if i.level == "warning" and i.rule in STRICT_RULES else i for i in issues]


def cmd_validate(args: argparse.Namespace) -> int:
    root = paths.find_root()
    files = discover(root, [Path(p) for p in args.paths])
    issues: list[Issue] = []
    _, pron_issues = load_pronunciations(paths.shared_dir(root) / "pronunciations.yaml", root)
    issues.extend(pron_issues)
    if not files:
        issues.append(Issue("error", paths.display(paths.videos_dir(root), root), "no video.yaml found"))
    ok_videos = 0
    for f in files:
        video, vi = check_video_file(f, root)
        if args.strict:
            vi = strict(vi)
        issues.extend(vi)
        if video is not None and not any(i.level == "error" for i in vi):
            ok_videos += 1
    errors = [i for i in issues if i.level == "error"]
    warnings = [i for i in issues if i.level == "warning"]
    for i in errors + warnings:
        print(i, file=sys.stderr)
    if args.werror and warnings:
        errors += warnings
    status = "FAILED" if errors else "OK"
    mode = " (strict)" if args.strict else ""
    print(f"demo-videos validate{mode}: {status}: {len(files)} video(s), {ok_videos} valid, "
          f"{len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


def _video_yaml(root: Path, ref: str) -> Path:
    """`--video`: an id under videos/, or a path to a video directory or its video.yaml."""
    p = Path(ref)
    if p.suffix in (".yaml", ".yml") and p.is_file():
        return p
    if (p / "video.yaml").is_file() and ("/" in ref or ref.startswith(".")):
        return p / "video.yaml"
    return paths.videos_dir(root) / ref / "video.yaml"


def _find_video(root: Path, video_id: str):
    from .manifest import load_video

    path = _video_yaml(root, video_id)
    video, issues = load_video(path, root)
    errors = [i for i in issues if i.level == "error"]
    for i in errors:
        print(i, file=sys.stderr)
    return None if errors else video


def cmd_narrate(args: argparse.Namespace) -> int:
    import json

    from . import captions
    from .narrate import narrate_video

    root = paths.find_root()
    video = _find_video(root, args.video)
    if video is None:
        return 1
    cache = Path(args.cache_dir) if args.cache_dir else paths.cache_dir()
    print(f"demo-videos narrate: {video.id} (voice {video.voice}), cache {cache / 'tts'}")

    def show(r):
        n = r.narration
        if n.silent:
            state, extra = "silent", ""
        elif n.cache_hit:
            state, extra = "hit", ""
        else:
            state, extra = "miss", f"  synth {r.wall_s:5.2f}s  rtf {r.wall_s / n.duration_s:.2f}" if n.duration_s else ""
        print(f"  {r.scene}/{r.beat}: {state:<6} {n.duration_s:6.2f}s  {len(n.marks)} sentence(s)"
              f"{'  ' + n.cache_key[:12] if n.cache_key else ''}{extra}")

    try:
        res = narrate_video(video, root, cache, scenes=args.scene, progress=show)
    except Exception as e:  # noqa: BLE001
        print(f"demo-videos narrate: FAILED: {e}", file=sys.stderr)
        return 1
    rtf = res.rtf
    audio_total = sum(n.duration_s for n in res.narrations.values())
    print(f"demo-videos narrate: OK: {len(res.reports)} beat(s): {res.hits} hit(s), {res.misses} miss(es), "
          f"{res.silent} silent; {audio_total:.2f}s of narration"
          + (f"; synthesized {res.synthesized_s:.2f}s in {res.synth_wall_s:.2f}s "
             f"(engine start-up {res.engine_startup_s:.2f}s), real-time factor {rtf:.3f} without start-up, "
             f"{res.synth_wall_s / res.synthesized_s:.3f} with it"
             if rtf is not None else ""))
    if args.captions:
        out = Path(args.captions)
        tl = captions.draft_timeline(video, res.narrations)
        files = captions.write_outputs(video, tl, res.narrations, out)
        (out / "draft-timeline.json").write_text(json.dumps(tl, indent=2) + "\n", encoding="utf-8")
        print(f"draft captions (beats back to back, no footage): {files.srt}, {files.vtt}, "
              f"{files.transcript}, {files.chapters}")
    if args.json:
        Path(args.json).write_text(json.dumps({
            "video": video.id, "hits": res.hits, "misses": res.misses, "silent": res.silent,
            "synthesized_s": res.synthesized_s, "synth_wall_s": res.synth_wall_s,
            "engine_startup_s": res.engine_startup_s, "rtf": rtf,
            "beats": [{"scene": r.scene, "beat": r.beat, "cache_key": r.narration.cache_key,
                       "cache_hit": r.narration.cache_hit, "duration_s": r.narration.duration_s,
                       "audio": str(r.narration.audio) if r.narration.audio else None,
                       "wall_s": r.wall_s} for r in res.reports],
        }, indent=2) + "\n", encoding="utf-8")
    return 0


def _record_one(video_yaml: str, scene_id: str, takes_dir: str, stack_config: str | None,
                dry_run: bool, unreleased: bool = False) -> tuple[str, bool, str | None, str | None]:
    """Record one scene (in a worker process). Returns (scene, ok, take path, error)."""
    from .manifest import load_video
    from .recorder import CaptureCheckFailed, RecordError, record_scene
    from .stack import load as load_stack

    video, _ = load_video(Path(video_yaml))
    assert video is not None
    for attempt in range(1, CAPTURE_ATTEMPTS + 1):
        try:
            take = record_scene(video, video.scene(scene_id), Path(takes_dir), stack_config=load_stack(stack_config),
                                dry_run=dry_run, unreleased=unreleased)
            return scene_id, True, str(take.path), None
        except CaptureCheckFailed as e:
            # A duplicated or dropped frame is a capture flake (a busy CPU), not a script
            # error: every scene's setup() resets its state, so record it once more.
            if attempt < CAPTURE_ATTEMPTS:
                print(f"demo-videos record: {scene_id}: {e}; recording it again", file=sys.stderr, flush=True)
                continue
            return scene_id, False, str(e.take.path) if e.take else None, str(e)
        except RecordError as e:
            return scene_id, False, str(e.take.path) if e.take else None, str(e)
    raise AssertionError("unreachable")


#: Takes per scene when the capture check fails (other failures aren't retried).
CAPTURE_ATTEMPTS = 2


def cmd_record(args: argparse.Namespace) -> int:
    from .recorder import default_takes_dir
    from .stack import StackConfigError, load as load_stack

    root = paths.find_root()
    vy = _video_yaml(root, args.video)
    if not vy.is_file():
        print(f"demo-videos record: no video {args.video!r} ({paths.display(vy, root)} not found)", file=sys.stderr)
        return 2
    video, issues = check_video_file(vy, root)
    errors = [i for i in issues if i.level == "error"]
    if video is None or errors:
        for i in errors:
            print(i, file=sys.stderr)
        print("demo-videos record: fix the manifest first (demo-videos validate)", file=sys.stderr)
        return 2
    try:
        load_stack(args.stack_config)
    except StackConfigError as e:
        print(f"demo-videos record: {e}", file=sys.stderr)
        return 2
    if args.scene:
        scenes = []
        for sid in args.scene:
            try:
                sc = video.scene(sid)
            except KeyError:
                print(f"demo-videos record: {args.video} has no scene {sid!r} "
                      f"(scenes: {', '.join(s.id for s in video.scenes)})", file=sys.stderr)
                return 2
            if sc.kind != "app":
                print(f"demo-videos record: scene {sid!r} is a {sc.kind} scene; only app scenes are recorded "
                      "(the assembler renders slides)", file=sys.stderr)
                return 2
            scenes.append(sc)
    else:
        scenes = [s for s in video.scenes if s.kind == "app"]
    if not scenes:
        print(f"demo-videos record: {args.video} has no app scenes")
        return 0
    takes_dir = Path(args.takes_dir) if args.takes_dir else default_takes_dir(root)
    jobs = [(str(vy), s.id, str(takes_dir), args.stack_config, args.dry_run, args.unreleased) for s in scenes]
    results = []
    t0 = time.monotonic()
    if args.parallel > 1 and len(jobs) > 1 and any(s.lane for s in scenes):
        import multiprocessing
        from concurrent.futures import ProcessPoolExecutor

        with ProcessPoolExecutor(max_workers=args.parallel, mp_context=multiprocessing.get_context("spawn")) as ex:
            for r in run_lanes([(s.lane, j) for s, j in zip(scenes, jobs)], args.parallel,
                               lambda j: ex.submit(_record_one, *j)):
                results.append(r)
                _print_result(r)
    elif args.parallel > 1 and len(jobs) > 1:
        import multiprocessing
        from concurrent.futures import ProcessPoolExecutor

        with ProcessPoolExecutor(max_workers=args.parallel, mp_context=multiprocessing.get_context("spawn")) as ex:
            for r in ex.map(_record_one, *zip(*jobs)):
                results.append(r)
                _print_result(r)
    else:
        for j in jobs:
            r = _record_one(*j)
            results.append(r)
            _print_result(r)
    failed = [r for r in results if not r[1]]
    kind = "dry run" if args.dry_run else "recorded"
    print(f"demo-videos record: {len(results) - len(failed)}/{len(results)} scene(s) {kind} OK "
          f"in {time.monotonic() - t0:.0f} s")
    return 1 if failed else 0


#: Scenes in this lane record alone (nothing else at the same time), before every other scene.
SOLO_LANE = "solo"


def run_lanes(items, parallel, submit):
    """Run `items` [(lane, job)] at most `parallel` at once, so that two jobs of one lane never
    run at the same time (video.yaml `lane:`); lane `solo` jobs run one by one, alone, before
    the rest; jobs without a lane run whenever a slot is free. `submit(job)` returns a
    concurrent.futures Future. Yields each result as it finishes."""
    from concurrent.futures import FIRST_COMPLETED, wait

    solo = [j for lane, j in items if lane == SOLO_LANE]
    for j in solo:
        yield submit(j).result()
    pending = [(lane, j) for lane, j in items if lane != SOLO_LANE]
    running: dict = {}  # future -> lane
    while pending or running:
        busy = {lane for lane in running.values() if lane is not None}
        i = 0
        while i < len(pending) and len(running) < max(1, parallel):
            lane, j = pending[i]
            if lane is not None and lane in busy:
                i += 1
                continue
            running[submit(j)] = lane
            busy.add(lane)
            pending.pop(i)
        done, _ = wait(list(running), return_when=FIRST_COMPLETED)
        for f in done:
            running.pop(f)
            yield f.result()


def _print_result(r: tuple[str, bool, str | None, str | None]) -> None:
    scene, ok, take, err = r
    if ok:
        meta = json.loads((Path(take) / "meta.json").read_text())
        cap = meta.get("capture") or {}
        extra = f", {cap.get('frames')} frames, dup {cap.get('duplicated')}, drop {cap.get('dropped')}" if cap else ""
        print(f"{scene}: OK {meta['duration_s']:.1f} s{extra} -> {take}")
    else:
        print(f"{scene}: FAILED: {err}" + (f" (take {take})" if take else ""), file=sys.stderr)


def _load_video(root: Path, ref: str):
    """`--video` is an id under videos/, or a path to a video directory or video.yaml."""
    f = _video_yaml(root, ref)
    video, issues = check_video_file(f, root)
    errors = [i for i in issues if i.level == "error"]
    for i in errors:
        print(i, file=sys.stderr)
    if video is None or errors:
        raise SystemExit(f"demo-videos: {paths.display(f, root)} is not a valid video (see above)")
    return video


def cmd_assemble(args: argparse.Namespace) -> int:
    import logging

    from .assemble import AssemblyError, assemble_video
    from .recorder import Take

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(message)s")
    root = paths.find_root()
    video = _load_video(root, args.video)
    from .recorder import default_takes_dir

    takes_root = Path(args.takes) if args.takes else default_takes_dir(root)
    cache = Path(args.cache) if args.cache else paths.cache_dir()
    out = Path(args.out) if args.out else paths.out_dir(root, video.id)

    chosen: dict[str, str] = {}
    for spec in args.take or []:
        sid, sep, tid = spec.partition("=")
        if not sep or not sid or not tid:
            print(f"demo-videos assemble: --take wants SCENE=TAKE_ID, not {spec!r}", file=sys.stderr)
            return 2
        chosen[sid] = tid
    takes: dict[str, Take] = {}
    for scene in video.scenes:
        if scene.kind != "app":
            continue
        if scene.id in chosen:
            d = takes_root / video.id / scene.id / chosen[scene.id]
            if not (d / "meta.json").is_file():
                print(f"demo-videos assemble: --take {scene.id}={chosen[scene.id]}: no take at {d}", file=sys.stderr)
                return 1
            takes[scene.id] = Take(d.resolve())
            continue
        if args.synthetic_takes:
            from .testmedia import synthetic_take

            takes[scene.id] = synthetic_take(takes_root, video, scene)
            continue
        latest = takes_root / video.id / scene.id / "latest"
        if not (latest / "meta.json").is_file():
            print(f"demo-videos assemble: no take for scene {scene.id} at {latest} "
                  f"(run `demo-videos record --video {video.id} --scene {scene.id}` first)", file=sys.stderr)
            return 1
        takes[scene.id] = Take(latest.resolve())

    narrations = {}
    if args.fake_narration:
        from .testmedia import sine_narration

        for scene in video.scenes:
            for beat in scene.kept_beats:
                narrations[(scene.id, beat.id)] = sine_narration(scene, beat, cache / "fake-tts")
    else:
        from .narrate import narrate_video

        try:
            narrations = narrate_video(video, root, cache).narrations
        except Exception as e:  # noqa: BLE001
            print(f"demo-videos assemble: narration failed: {e} "
                  "(--fake-narration uses sine tones instead)", file=sys.stderr)
            return 1
    try:
        result = assemble_video(video, takes, narrations, out, work_dir=Path(args.work) if args.work else None,
                                parallel=args.parallel)
    except AssemblyError as e:
        print(f"demo-videos assemble: {e}", file=sys.stderr)
        return 1
    print(f"demo-videos assemble: {result.mp4} ({result.duration_s:.2f} s, {len(result.warnings)} warning(s))")
    for w in result.warnings:
        print(f"  warning: {w}")
    return 0


def cmd_locate(args: argparse.Namespace) -> int:
    from .locate import describe, locate, parse_time

    root = paths.find_root()
    if args.timeline:
        candidates = [Path(args.timeline)]
    elif args.video.endswith(".json"):
        candidates = [Path(args.video)]
    else:
        data = paths.data_dir(root)
        candidates = [
            paths.out_dir(root, args.video) / "timeline.json",
            data / "published" / args.video / "latest" / "timeline.json",
            Path("/data/published") / args.video / "latest" / "timeline.json",
        ]
    found = next((c for c in candidates if c.is_file()), None)
    if found is None:
        print("demo-videos locate: no timeline.json; looked in:\n  " + "\n  ".join(map(str, candidates)), file=sys.stderr)
        return 1
    try:
        t = parse_time(args.time)
        print(describe(locate(found, t)))
    except ValueError as e:
        print(f"demo-videos locate: {e}", file=sys.stderr)
        return 1
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    from .render import RenderOptions, dry_run, parse_apps, published_dir, render, write_index, write_site

    root = paths.find_root()
    if args.index_only:
        write_index(root, published_dir(root))
        print(f"demo-videos render: wrote {published_dir(root) / 'index.json'}")
        return 0
    if args.site_only:
        write_site(root, published_dir(root))
        print(f"demo-videos render: wrote {published_dir(root) / 'index.html'}")
        return 0
    if args.jobs < 1 or args.parallel < 1:
        print("demo-videos render: --jobs and --parallel must be at least 1", file=sys.stderr)
        return 2
    if not args.video and not args.changed:
        print("demo-videos render: give --video <id>, --changed, --site-only or --index-only", file=sys.stderr)
        return 2
    if args.apps is not None and not args.changed:
        print("demo-videos render: --apps goes with --changed (--video renders whatever its apps)", file=sys.stderr)
        return 2
    from .recorder import default_takes_dir

    opts = RenderOptions(takes_dir=Path(args.takes_dir) if args.takes_dir else default_takes_dir(root),
                         stack_config=args.stack_config, record_parallel=args.parallel, jobs=args.jobs,
                         stop_file=Path(args.stop_file) if args.stop_file else None,
                         rerecord=bool(args.rerecord), apps=parse_apps(args.apps))
    if args.dry_run:
        return dry_run(root, video=args.video, changed=args.changed, opts=opts)
    rc, _ = render(root, video=args.video, changed=args.changed, opts=opts)
    return rc


def _scene_plan(root: Path, video, takes_root: Path, rerecord):
    from .fingerprint import Fingerprinter, plan_scenes

    fps = Fingerprinter(root).video(video)
    return plan_scenes(takes_root, fps, rerecord=rerecord)


def cmd_takes(args: argparse.Namespace) -> int:
    """Each app scene's footage fingerprint and whether a take has it (what `recut` and the
    render would record), or (--manifest) the published-takes manifest."""
    from .recorder import default_takes_dir
    from .render import explain

    root = paths.find_root()
    takes_root = Path(args.takes_dir) if args.takes_dir else default_takes_dir(root)
    if args.manifest:
        return _write_manifest(root, Path(args.manifest), Path(args.published) if args.published else None)
    ids = args.video or [f.parent.name for f in discover(root)]
    out: dict = {}
    for vid in ids:
        video = _load_video(root, vid)
        plan = _scene_plan(root, video, takes_root, False)
        if args.json:
            out[vid] = {p.scene: {"fingerprint": p.fingerprint.value, "take": p.take.name if p.take else None,
                                  "inputs": p.fingerprint.inputs if args.inputs else None} for p in plan}
            continue
        n = sum(p.record for p in plan)
        print(f"{vid}: {len(plan) - n} of {len(plan)} app scene(s) have a take for their footage, {n} to record")
        for line in explain(takes_root, plan):
            print("  " + line)
        if args.inputs:
            for p in plan:
                print(f"  {p.scene} inputs:")
                for k, v in sorted(p.fingerprint.inputs.items()):
                    print(f"    {k} {v[:16]}")
    if args.json:
        print(json.dumps(out, indent=2))
    return 0


def _write_manifest(root: Path, dest: Path, published: Path | None) -> int:
    """The published-takes manifest from a published directory (default: this machine's):
    each video's latest build, its scenes' current footage fingerprints and the takes that
    build used (build.json `scenes`, else timeline.json). Only videos whose latest build is
    their current one (index.json) go in: a stale build's takes may not match the tree."""
    from . import fingerprint as fpmod
    from .render import _read_json, find_videos, published_dir

    pub = published or published_dir(root)
    index = _read_json(pub / "index.json") or {}
    current = {v.get("id"): v for v in index.get("videos") or []}
    videos: dict = {}
    skipped: list[str] = []
    for c in find_videos(root):
        v = current.get(c.id) or {}
        latest = (v.get("latest") or {}).get("hash")
        if c.video is None or not latest or v.get("state") != "done" or v.get("hash") != latest:
            skipped.append(c.id)
            continue
        bdir = pub / c.id / latest
        bj = _read_json(bdir / "build.json") or {}
        used = {sid: sc.get("take") for sid, sc in (bj.get("scenes") or {}).items()}
        if not used:
            tl = _read_json(bdir / "timeline.json") or {}
            used = {sc["scene"]: sc["take"] for sc in tl.get("scenes") or [] if sc.get("take")}
        scenes = {sid: {"fingerprint": fp.value, "take": used[sid]} for sid, fp in c.fps.items() if used.get(sid)}
        if scenes:
            videos[c.id] = {"build": latest, "commit": (bj.get("commit") or {}).get("sha"), "scenes": scenes}
    doc = {"format": fpmod.MANIFEST_FORMAT,
           "about": "Published scene takes (in the takes directory of the machine that rendered "
                    "them) and their footage fingerprints: demo-videos render links each take whose "
                    "fingerprint is still the "
                    "scene's current one instead of recording it again (pipeline/FORMATS.md section 11). "
                    "Written by `demo-videos takes --manifest`.",
           "videos": videos}
    dest.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    n = sum(len(v["scenes"]) for v in videos.values())
    print(f"demo-videos takes: wrote {dest}: {n} scene take(s) of {len(videos)} video(s)"
          + (f"; not current, left out: {', '.join(skipped)}" if skipped else ""))
    return 0


def cmd_recut(args: argparse.Namespace) -> int:
    """Re-record only the named scenes and the scenes whose footage changed, re-voice the
    changed lines and reassemble, reusing every other take (FORMATS.md section 11)."""
    from .recorder import default_takes_dir

    root = paths.find_root()
    video = _load_video(root, args.video)
    takes_root = Path(args.takes_dir) if args.takes_dir else default_takes_dir(root)
    for sid in args.scene or []:
        try:
            sc = video.scene(sid)
        except KeyError:
            print(f"demo-videos recut: {video.id} has no scene {sid!r} "
                  f"(scenes: {', '.join(s.id for s in video.scenes)})", file=sys.stderr)
            return 2
        if sc.kind != "app":
            print(f"demo-videos recut: {sid!r} is a {sc.kind} scene; only app scenes are recorded", file=sys.stderr)
            return 2
    rerecord = True if args.all else list(args.scene or [])
    plan = _scene_plan(root, video, takes_root, rerecord)
    to_record = [p.scene for p in plan if p.record]
    from .render import explain

    print(f"demo-videos recut: {video.id}: {len(plan) - len(to_record)} of {len(plan)} app scene(s) reuse "
          f"their take, {len(to_record)} to record")
    for line in explain(takes_root, plan):
        print("  " + line)
    if args.plan:
        return 0
    common = ["--stack-config", args.stack_config] if args.stack_config else []
    if to_record:
        if video.seed and not args.no_seed:
            from .seedretry import ensure_for

            argv = ["seed", "--reset", *common]
            for app in video.seed:
                argv += ["--app", app]
            for app in ensure_for(list(video.seed)):
                argv += ["--ensure", app]
            print(f"demo-videos recut: demo-videos {' '.join(argv)}", flush=True)
            if main(argv) != 0:
                return 1
        argv = ["record", "--video", video.id, "--takes-dir", str(takes_root), "--parallel", str(args.parallel),
                *common]
        for sid in to_record:
            argv += ["--scene", sid]
        print(f"demo-videos recut: demo-videos {' '.join(argv)}", flush=True)
        if main(argv) != 0:
            return 1
    plan = _scene_plan(root, video, takes_root, False)
    argv = ["assemble", "--video", video.id, "--takes", str(takes_root)]
    for p in plan:
        if p.take is not None:
            argv += ["--take", f"{p.scene}={p.take.name}"]
    for opt in ("out", "cache", "work"):
        if getattr(args, opt):
            argv += [f"--{opt}", getattr(args, opt)]
    print(f"demo-videos recut: demo-videos {' '.join(argv)}", flush=True)
    return main(argv)


def cmd_splice(args: argparse.Namespace) -> int:
    """Re-assemble only the named scenes, and reuse every other scene out of a base build's
    MP4 (by default the published video): demo_videos/splice.py."""
    import logging

    from . import splice
    from .assemble import AssemblyError
    from .recorder import Take, default_takes_dir

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(message)s")
    root = paths.find_root()
    video = _load_video(root, args.video)
    cache = Path(args.cache) if args.cache else paths.cache_dir()
    out = Path(args.out) if args.out else paths.data_dir(root) / "splice" / video.id
    fresh = list(dict.fromkeys(args.scene))
    try:
        if args.base:
            base = splice.load_base(Path(args.base), video)
        else:
            base = splice.published_base(root, video, url=args.release_url, cache=cache, refresh=args.refresh)
        parts = splice.plan_splice(video, base.timeline, fresh)
    except splice.SpliceError as e:
        print(f"demo-videos splice: {e}", file=sys.stderr)
        return 2
    reused = [p.scene for p in parts if not p.fresh]
    dropped = splice.dropped_scenes(video, base.timeline)
    print(f"demo-videos splice: {video.id} from {base.source}: re-assemble {', '.join(fresh)}; "
          f"reuse {', '.join(reused) or 'nothing'}"
          + (f"; cut {', '.join(dropped)} (not in video.yaml)" if dropped else ""), flush=True)

    # what the reused scenes say now, against what the base spoke (before narrating anything)
    narrations: dict = {}
    if args.fake_narration:
        from .testmedia import sine_narration

        for scene in video.scenes:
            for beat in scene.kept_beats:
                narrations[(scene.id, beat.id)] = sine_narration(scene, beat, cache / "fake-tts")
        keys = {k: {n.cache_key} for k, n in narrations.items() if n.cache_key}
        old_keys: dict = {}
    else:
        try:
            keys = splice.narration_keys(video, root, reused)
            old_keys = splice.older_cut_keys(video, root, reused)
        except Exception as e:  # noqa: BLE001
            print(f"demo-videos splice: can't work out the reused scenes' narration keys ({e}); "
                  "their narration isn't checked", file=sys.stderr)
            keys, old_keys = {}, {}
    errors, _ = splice.check_narration(video, parts, base.timeline, keys, old_keys)
    if errors:
        for e in errors:
            print(f"demo-videos splice: {e}", file=sys.stderr)
        return 2

    takes_root = Path(args.takes) if args.takes else default_takes_dir(root)
    takes: dict[str, Take] = {}
    for sid in fresh:
        scene = next((s for s in video.scenes if s.id == sid), None)
        if scene is None or scene.kind != "app":
            continue
        if args.synthetic_takes:
            from .testmedia import synthetic_take

            takes[sid] = synthetic_take(takes_root, video, scene)
            continue
        latest = takes_root / video.id / sid / "latest"
        if not (latest / "meta.json").is_file():
            print(f"demo-videos splice: no take for scene {sid} at {latest} "
                  f"(run `demo-videos record --video {video.id} --scene {sid}` first)", file=sys.stderr)
            return 1
        takes[sid] = Take(latest.resolve())
    if not args.fake_narration:
        from .narrate import narrate_video

        try:
            narrations = narrate_video(video, root, cache, scenes=fresh).narrations
        except Exception as e:  # noqa: BLE001
            print(f"demo-videos splice: narration failed: {e}", file=sys.stderr)
            return 1
    try:
        res = splice.splice_video(video, base, fresh, takes, narrations, out, keys=keys, old_keys=old_keys,
                                  work_dir=Path(args.work) if args.work else None, parallel=args.parallel,
                                  video_takes=takes_root / video.id, cache=cache)
    except (splice.SpliceError, AssemblyError) as e:
        print(f"demo-videos splice: {e}", file=sys.stderr)
        return 1
    copied = sum(1 for v in res.reused.values() if v == "copy")
    print(f"demo-videos splice: {res.mp4} ({res.duration_s:.2f} s): {len(res.fresh)} scene(s) re-assembled, "
          f"{len(res.reused)} reused ({copied} with the base's video bit for bit, "
          f"{len(res.reused) - copied} re-encoded), {len(res.warnings)} warning(s)")
    for w in res.warnings:
        print(f"  warning: {w}")
    return 0


def cmd_releases(args: argparse.Namespace) -> int:
    """The release pins (demo_videos/releases.py)."""
    from . import releases

    return releases.main(args)



def cmd_revoice(args: argparse.Namespace) -> int:
    """New narration over a built video's picture: demo_videos/revoice.py."""
    import logging

    from . import revoice, splice
    from .assemble import AssemblyError

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(message)s")
    root = paths.find_root()
    video = _load_video(root, args.video)
    cache = Path(args.cache) if args.cache else paths.cache_dir()
    out = Path(args.out) if args.out else paths.data_dir(root) / "splice" / video.id
    if args.base and Path(args.base).resolve() == out.resolve():
        print(f"demo-videos revoice: the base {args.base} can't also be the output: copy it first "
              f"(for example to {paths.data_dir(root) / 'base' / video.id}) and pass that as --base", file=sys.stderr)
        return 2
    try:
        if args.base:
            base = splice.load_base(Path(args.base), video)
        else:
            base = splice.published_base(root, video, url=args.release_url, cache=cache, refresh=args.refresh)
        splice.plan_splice(video, base.timeline, [])
    except splice.SpliceError as e:
        print(f"demo-videos revoice: {e}", file=sys.stderr)
        return 2

    # what each beat says now, against what the base spoke
    narrations: dict = {}
    if args.fake_narration:
        from .testmedia import sine_narration

        for scene in video.scenes:
            for beat in scene.kept_beats:
                narrations[(scene.id, beat.id)] = sine_narration(scene, beat, cache / "fake-tts")
        keys = {k: {n.cache_key} for k, n in narrations.items() if n.cache_key}
        old_keys: dict = {}
    else:
        keys = splice.narration_keys(video, root)
        old_keys = splice.older_cut_keys(video, root)
    entries = {(n.get("scene"), n.get("beat")): n for n in base.timeline.get("narration") or []}
    only = set(args.scene or [])
    unknown = only - {s.id for s in video.scenes}
    if unknown:
        print(f"demo-videos revoice: no scene {', '.join(sorted(unknown))} in {video.id}", file=sys.stderr)
        return 2
    changed: dict[str, list[str]] = {}
    for scene in video.scenes:
        if only and scene.id not in only:
            continue
        gone = sorted(b for s, b in entries if s == scene.id and b not in {k.id for k in scene.kept_beats})
        if gone:
            print(f"demo-videos revoice: {scene.id}: the base narrates {', '.join(gone)}, which the video no longer "
                  f"has; cutting a beat changes the footage, so re-assemble the scene from a take: "
                  f"demo-videos splice --scene {scene.id}", file=sys.stderr)
            return 2
        for beat in scene.kept_beats:
            e = entries.get((scene.id, beat.id))
            if beat.silent and e is None:
                continue
            now = keys.get((scene.id, beat.id), set())
            same = now if only else now | old_keys.get((scene.id, beat.id), set())  # --scene: re-synthesize older cuts too
            if beat.silent or e is None or e.get("cache_key") not in same:
                changed.setdefault(scene.id, []).append(beat.id)
    if not changed:
        print(f"demo-videos revoice: {video.id}: nothing to revoice (every beat says what {base.source} says)")
        return 0
    if not args.fake_narration:
        from .narrate import narrate_video

        try:
            narrations = narrate_video(video, root, cache, scenes=list(changed)).narrations
        except Exception as e:  # noqa: BLE001
            print(f"demo-videos revoice: narration failed: {e}", file=sys.stderr)
            return 1
    plans = {}
    try:
        for sid, beats in changed.items():
            scene = video.scene(sid)
            silent = [b.id for b in scene.kept_beats if b.id in beats and b.silent]
            if silent:
                raise revoice.RevoiceError(f"{sid}: {', '.join(silent)} is silent now; re-assemble the scene from a "
                                           "take (demo-videos splice --scene)")
            base_scene = next(x for x in base.timeline["scenes"] if x.get("scene") == sid)
            plans[sid] = revoice.plan_scene(
                base_scene, [x for x in base.timeline.get("segments") or [] if x.get("scene") == sid],
                [x for x in base.timeline.get("narration") or [] if x.get("scene") == sid],
                {b: (narrations[(sid, b)].duration_s, narrations[(sid, b)].cache_key) for b in beats},
                {b.id: b.hold_min_s for b in scene.kept_beats if b.hold_min_s})
    except revoice.RevoiceError as e:
        print(f"demo-videos revoice: {e}", file=sys.stderr)
        return 2
    for sid, plan in plans.items():
        for b in plan.beats:
            how = (f"{b.frames} frame(s) held" if b.frames > 0 else
                   f"{-b.frames} held frame(s) dropped" if b.frames < 0 else "the picture is unchanged")
            print(f"  {sid}/{b.beat}: {b.old_s:.2f} s -> {b.new_s:.2f} s, {how}", flush=True)
    try:
        res = splice.splice_video(video, base, [], {}, narrations, out, keys=keys, old_keys=old_keys,
                                  work_dir=Path(args.work) if args.work else None, parallel=args.parallel,
                                  revoiced=plans, cache=cache)
    except (splice.SpliceError, AssemblyError) as e:
        print(f"demo-videos revoice: {e}", file=sys.stderr)
        return 1
    print(f"demo-videos revoice: {res.mp4} ({res.duration_s:.2f} s): {len(plans)} scene(s) revoiced, "
          f"{len(res.reused) - len(plans)} reused, {len(res.warnings)} warning(s)")
    for w in res.warnings:
        print(f"  warning: {w}")
    return 0


def cmd_stage(args: argparse.Namespace) -> int:
    """A build's MP4 into the library draft release, and its captions, poster and timeline into
    docs/assets/videos/<id>/: demo_videos/stage.py."""
    from . import stage

    root = paths.find_root()
    video = _load_video(root, args.video)
    build = Path(args.build) if args.build else stage.default_build(root, video.id)
    repo = args.repo or stage.default_repo()
    try:
        res = stage.stage_video(root, video, build, repo, dry_run=args.dry_run, upload=not args.no_upload)
    except stage.StageError as e:
        print(f"demo-videos stage: {e}", file=sys.stderr)
        return 1
    docs = stage.docs_dir(root, video.id)
    where = f"the {stage.LIBRARY_TAG} draft release of {repo}"
    if args.dry_run:
        print(f"demo-videos stage: dry run: {paths.display(build, root)} is a whole build; its MP4 would go to "
              f"{where} as {res.asset} ({res.size} bytes, sha256 {res.sha256}), and its captions, poster and "
              f"timeline.json to {paths.display(docs, root)}/. Nothing was uploaded or copied.")
        return 0
    print(f"demo-videos stage: using the build {paths.display(build, root)}")
    if args.no_upload:
        print(f"demo-videos stage: --no-upload: {res.asset} was not uploaded; a maintainer stages this build "
              f"before the merge")
    else:
        print(f"demo-videos stage: {res.asset} {'uploaded to' if res.uploaded else 'is already in'} {where}")
    print("Copied into the docs; commit these files:")
    for f in res.copied:
        print(f"  {paths.display(f, root)}")
    print("Next: commit them with your changes under demo-videos/, and open a draft pull request. When it "
          "merges, the deploy copies the MP4 onto the docs release (demo-videos/README.md, Publish a Video "
          "to the Docs Site).")
    return 0


def cmd_seed(args: argparse.Namespace) -> int:
    from . import seeding, seedretry
    from .stack import StackConfigError, load

    root = paths.find_root()
    if args.list:
        for name in seeding.available(root):
            print(name)
        return 0
    try:
        stack = load(args.stack_config)
    except StackConfigError as e:
        print(f"demo-videos seed: {e}", file=sys.stderr)
        return 2
    ensure = [a for a in dict.fromkeys(args.ensure or []) if not args.app or a not in args.app]
    retry_s = args.wait_s if args.retry_s is None else args.retry_s
    print(f"demo-videos seed: {', '.join(args.app) if args.app else 'every app'}"
          f"{' (reset)' if args.reset else ''}{', then ' + ', '.join(ensure) if ensure else ''}"
          f", stack config {stack.source}"
          f"{f', retrying transient failures for up to {retry_s:.0f} s' if retry_s > 0 else ''}", flush=True)
    if args.wait_s > 0:
        seeding.wait_ready(root, stack, (args.app + ensure) if args.app else None, args.wait_s,
                           log=lambda m: print(m, flush=True))
    try:
        results = seedretry.run(root, stack, args.app, reset=args.reset, ensure=ensure, retry_s=retry_s,
                              log=lambda m: print(m, flush=True))
    except Exception as e:  # noqa: BLE001 - an unknown app, or no seed package
        print(f"demo-videos seed: {e}", file=sys.stderr)
        results = []
        if args.json:
            Path(args.json).write_text(json.dumps({**seeding.results_json([], args.reset), "ok": False,
                                                   "error": str(e)}, indent=2) + "\n")
        return 2
    report = seeding.results_json(results, args.reset)
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(report, indent=2) + "\n")
    parts = [f"{r.app} {'ok' if r.ok else 'FAILED'} ({r.stats.changes} change(s))" for r in results]
    print(f"demo-videos seed: {'OK' if report['ok'] else 'FAILED'}: {report['changes']} change(s) in total; "
          + ", ".join(parts), flush=True)
    return 0 if report["ok"] else 1


def cmd_stack_merge(args: argparse.Namespace) -> int:
    """The base stack config plus fragments (apps that aren't part of the Crucible deployment,
    such as GraySpace), as one file: pipeline/demo_videos/stackmerge.py."""
    from . import stackmerge
    from .stack import StackConfigError, parse

    base = Path(args.base) if args.base and Path(args.base).is_file() else None
    frags = [Path(f) for f in args.fragment or [] if Path(f).is_file()]
    try:
        data = stackmerge.merge_files(base, frags)
        parse(data, args.out)  # the merged file must load
    except (stackmerge.StackMergeError, StackConfigError) as e:
        print(f"demo-videos stack-merge: {e}", file=sys.stderr)
        return 2
    sources = ([str(base)] if base else ["<default>"]) + [str(f) for f in frags]
    stackmerge.write(Path(args.out), data, sources)
    added = sorted(set(data.get("apps") or {}) - set((stackmerge._load(base) if base else {}).get("apps") or {}))
    print(f"demo-videos stack-merge: wrote {args.out} from {', '.join(sources)}"
          f"{'; added ' + ', '.join(added) if added else ''}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="demo-videos", description="Code-defined Crucible demo videos.")
    p.add_argument("--version", action="version", version=f"demo-videos {__version__}")
    sub = p.add_subparsers(dest="command", required=True, metavar="command")

    v = sub.add_parser("validate", help="check video manifests and their scene scripts")
    v.add_argument("paths", nargs="*", help="video.yaml files or video directories (default: every videos/*/video.yaml)")
    v.add_argument("--strict", action="store_true",
                   help="final-check mode: every Revision 3 rule warning (stack caveats, slides, closing card) is an error")
    v.add_argument("--werror", action="store_true", help="treat every warning as an error")
    v.set_defaults(func=cmd_validate)

    r = sub.add_parser("record", help="record app scenes into takes")
    r.add_argument("--video", required=True, help="video id (or a path to a video directory)")
    r.add_argument("--scene", action="append", help="scene id (repeatable; default: every app scene)")
    r.add_argument("--dry-run", action="store_true", help="no capture; skip submits=True actions")
    r.add_argument("--unreleased", action="store_true",
                   help="record even if the app clones aren't at their release pins (releases.yaml): "
                        "a draft take, never reused or published")
    r.add_argument("--parallel", type=int, default=1, metavar="N", help="record up to N scenes at once")
    r.add_argument("--takes-dir", help="where takes go (default: $DEMO_VIDEOS_TAKES_DIR or <repo>/.takes)")
    r.add_argument("--stack-config", help="stack config YAML (default: $DEMO_VIDEOS_STACK_CONFIG, "
                   "else fixtures only)")
    r.set_defaults(func=cmd_record)

    n = sub.add_parser("narrate", help="synthesize narration for every beat (cached)")
    n.add_argument("--video", required=True, help="video id (or a path to a video directory)")
    n.add_argument("--scene", action="append", help="scene id (repeatable; default: every scene)")
    n.add_argument("--cache-dir", help="cache root (default $DEMO_VIDEOS_CACHE or ~/.cache/demo-videos); entries in <cache>/tts/")
    n.add_argument("--captions", metavar="DIR", help="also write draft SRT/VTT/transcript/chapters, beats back to back")
    n.add_argument("--json", metavar="FILE", help="write a JSON report (hits, misses, real-time factor, per beat)")
    n.set_defaults(func=cmd_narrate)

    a = sub.add_parser("assemble", help="assemble takes, slides and narration into the MP4")
    a.add_argument("--video", required=True, help="video id (or a path to a video directory)")
    a.add_argument("--takes", help="takes directory (default: $DEMO_VIDEOS_TAKES_DIR or <repo>/.takes)")
    a.add_argument("--cache", help="narration cache root (default: $DEMO_VIDEOS_CACHE or ~/.cache/demo-videos)")
    a.add_argument("--out", help="output directory (default: $DEMO_VIDEOS_DATA/out/<video>)")
    a.add_argument("--work", help="per-scene render cache (default: <out>/.work)")
    a.add_argument("--take", action="append", metavar="SCENE=TAKE_ID",
                   help="use this take of the scene (repeatable; default: the scene's latest take)")
    a.add_argument("--parallel", type=int, default=2, help="scenes rendered at once (at most 2)")
    a.add_argument("--fake-narration", action="store_true", help="test aid: sine tones instead of Kokoro")
    a.add_argument("--synthetic-takes", action="store_true", help="test aid: testsrc takes instead of recordings")
    a.add_argument("-v", "--verbose", action="store_true")
    a.set_defaults(func=cmd_assemble)

    rd = sub.add_parser("render", help="record, narrate, assemble and publish")
    g = rd.add_mutually_exclusive_group()
    g.add_argument("--video", action="append", help="render this video, whatever its state (repeatable)")
    g.add_argument("--changed", action="store_true", help="every video whose content hash has no finished build")
    g.add_argument("--site-only", action="store_true",
                   help="only regenerate index.json and the page (index.html) in the published directory")
    g.add_argument("--index-only", action="store_true",
                   help="only regenerate index.json, not the page")
    rd.add_argument("--takes-dir", help="takes (default: $DEMO_VIDEOS_TAKES_DIR or <repo>/.takes)")
    rd.add_argument("--stack-config", help="stack config YAML (default: $DEMO_VIDEOS_STACK_CONFIG)")
    rd.add_argument("--parallel", type=int, default=1, metavar="N", help="record up to N scenes of a video at once")
    rd.add_argument("--jobs", type=int, default=1, metavar="N",
                    help="render up to N videos at once, never two that share an app (default 1)")
    rd.add_argument("--stop-file", metavar="PATH",
                    help="once PATH exists, start no further video (the running ones finish)")
    rd.add_argument("--apps", metavar="A,B", default=None,
                    help="with --changed: the apps that are up (comma-separated; '' for none). A video "
                         "needing any other app is held: not rendered, its status left as it was "
                         "(default: $DEMO_VIDEOS_SEED_APPS if set, else every app is up)")
    rd.add_argument("--dry-run", action="store_true",
                    help="print what would render, be held or be skipped, and why; change nothing")
    rd.add_argument("--rerecord", action="store_true",
                    help="record every app scene, even those with a take for their footage fingerprint")
    rd.set_defaults(func=cmd_render)

    rc = sub.add_parser("recut", help="re-record only the named or changed scenes, re-voice changed lines, "
                        "reassemble (every other take reused)")
    rc.add_argument("video", help="video id (or a path to a video directory)")
    rc.add_argument("--scene", action="append", help="record this scene even if its take is current (repeatable)")
    rc.add_argument("--all", action="store_true", help="record every app scene")
    rc.add_argument("--plan", action="store_true", help="only print what would be recorded and why")
    rc.add_argument("--no-seed", action="store_true", help="don't run `seed --reset` before recording")
    rc.add_argument("--parallel", type=int, default=1, metavar="N", help="record up to N scenes at once")
    rc.add_argument("--takes-dir", help="takes (default: $DEMO_VIDEOS_TAKES_DIR or <repo>/.takes)")
    rc.add_argument("--stack-config", help="stack config YAML (default: $DEMO_VIDEOS_STACK_CONFIG)")
    rc.add_argument("--out", help="output directory (default: $DEMO_VIDEOS_DATA/out/<video>)")
    rc.add_argument("--cache", help="narration cache root (default: $DEMO_VIDEOS_CACHE or ~/.cache/demo-videos)")
    rc.add_argument("--work", help="per-scene render cache (default: <out>/.work)")
    rc.set_defaults(func=cmd_recut)

    sp = sub.add_parser("splice", help="re-assemble only the named scenes of a published video, and reuse "
                        "every other scene straight out of its MP4 (no takes needed for them)")
    sp.add_argument("--video", required=True, help="video id (or a path to a video directory)")
    sp.add_argument("--scene", action="append", required=True,
                    help="re-assemble this scene: an app scene from its latest take, or a slide scene (repeatable)")
    sp.add_argument("--base", metavar="DIR",
                    help="the build to reuse: a directory with its MP4 and timeline.json (default: the published "
                         "video, its MP4 from the latest docs release and its timeline from "
                         "docs/assets/videos/<video>/)")
    sp.add_argument("--release-url", metavar="URL",
                    help="without --base: where the published MP4s are (default: $DEMO_VIDEOS_RELEASE_URL, "
                         "else the latest docs release of cmu-sei/crucible)")
    sp.add_argument("--refresh", action="store_true", help="without --base: download the published MP4 again")
    sp.add_argument("--out", help="output directory (default: $DEMO_VIDEOS_DATA/splice/<video>)")
    sp.add_argument("--takes", help="takes directory (default: $DEMO_VIDEOS_TAKES_DIR or <repo>/.takes)")
    sp.add_argument("--cache", help="cache root: narration, and the downloaded MP4 (default: $DEMO_VIDEOS_CACHE "
                    "or ~/.cache/demo-videos)")
    sp.add_argument("--work", help="per-scene render cache (default: <out>/.work)")
    sp.add_argument("--parallel", type=int, default=2, help="scenes rendered at once (at most 2)")
    sp.add_argument("--fake-narration", action="store_true", help="test aid: sine tones instead of Kokoro")
    sp.add_argument("--synthetic-takes", action="store_true", help="test aid: testsrc takes instead of recordings")
    sp.add_argument("-v", "--verbose", action="store_true")
    sp.set_defaults(func=cmd_splice)

    rv = sub.add_parser("revoice", help="new narration over a built video's picture: only the beats whose "
                        "narration changed are synthesized, and frames are held or dropped to fit (no takes, "
                        "no stack)")
    rv.add_argument("--video", required=True, help="video id (or a path to a video directory)")
    rv.add_argument("--scene", action="append",
                    help="only this scene (repeatable); its beats are also re-synthesized when the base spoke "
                         "them under an older narration cut")
    rv.add_argument("--base", metavar="DIR",
                    help="the build to revoice: a directory with its MP4 and timeline.json (default: the "
                         "published video)")
    rv.add_argument("--release-url", metavar="URL", help="without --base: where the published MP4s are")
    rv.add_argument("--refresh", action="store_true", help="without --base: download the published MP4 again")
    rv.add_argument("--out", help="output directory (default: $DEMO_VIDEOS_DATA/splice/<video>)")
    rv.add_argument("--cache", help="cache root: narration, and the downloaded MP4 (default: $DEMO_VIDEOS_CACHE "
                    "or ~/.cache/demo-videos)")
    rv.add_argument("--work", help="per-scene render cache (default: <out>/.work)")
    rv.add_argument("--parallel", type=int, default=2, help="scenes rendered at once (at most 2)")
    rv.add_argument("--fake-narration", action="store_true", help="test aid: sine tones instead of Kokoro")
    rv.add_argument("-v", "--verbose", action="store_true")
    rv.set_defaults(func=cmd_revoice)

    sg = sub.add_parser("stage", help="upload a build's MP4 to the library draft release (by checksum), and copy "
                        "its captions, poster and timeline into docs/assets/videos/<video>/")
    sg.add_argument("--video", required=True, help="video id (or a path to a video directory)")
    sg.add_argument("--build", metavar="DIR",
                    help="the build: <output_name>.mp4, its .vtt, poster.jpg and timeline.json (default: "
                         "$DEMO_VIDEOS_DATA/splice/<video>/ when it exists, else "
                         "$DEMO_VIDEOS_DATA/published/<video>/latest/)")
    sg.add_argument("--repo", metavar="OWNER/NAME",
                    help="the repository whose library to use (default: $GITHUB_REPOSITORY, else cmu-sei/crucible)")
    sg.add_argument("--dry-run", action="store_true", help="only check the build; upload and copy nothing")
    sg.add_argument("--no-upload", action="store_true",
                    help="make the poster and copy the files into the docs, but upload nothing (no gh needed)")
    sg.set_defaults(func=cmd_stage)

    tk = sub.add_parser("takes", help="each app scene's footage fingerprint, and whether a take has it")
    tk.add_argument("--video", action="append", help="video id (repeatable; default: every video)")
    tk.add_argument("--takes-dir", help="takes (default: $DEMO_VIDEOS_TAKES_DIR or <repo>/.takes)")
    tk.add_argument("--inputs", action="store_true", help="also list each fingerprint's inputs")
    tk.add_argument("--json", action="store_true", help="JSON instead of text")
    tk.add_argument("--manifest", metavar="FILE",
                    help="write the published-takes manifest (pipeline/published-takes.json) instead")
    tk.add_argument("--published", metavar="DIR", help="with --manifest: the published directory to read")
    tk.set_defaults(func=cmd_takes)

    rl = sub.add_parser("releases", help="the app release each repository is pinned at (releases.yaml), "
                        "against the latest GitHub releases")
    g = rl.add_mutually_exclusive_group()
    g.add_argument("--check", action="store_true", help="list each pin and the latest release (default)")
    g.add_argument("--update", action="append", metavar="REPO=TAG", help="re-pin a repository (repeatable)")
    rl.set_defaults(func=cmd_releases)

    sd = sub.add_parser("seed", help="seed the Brightwater scenario into the stack's apps (idempotent)")
    sd.add_argument("--app", action="append", help="app to seed (repeatable; default: every app in seed/)")
    sd.add_argument("--reset", action="store_true", help="delete the app's seeded objects first, then seed")
    sd.add_argument("--stack-config", help="stack config YAML (default: $DEMO_VIDEOS_STACK_CONFIG)")
    sd.add_argument("--json", metavar="FILE", help="write the results (per app: ok, changes) as JSON")
    sd.add_argument("--list", action="store_true", help="list the apps that have a seed module")
    sd.add_argument("--wait-s", type=float, default=0, metavar="S",
                    help="first wait up to S seconds for Keycloak and each app's API to answer (default 0)")
    sd.add_argument("--retry-s", type=float, default=None, metavar="S",
                    help="seed an app again while it fails with connection refused, a timeout or HTTP 5xx, "
                         "with backoff, for up to S seconds of waiting per app (default: --wait-s)")
    sd.add_argument("--ensure", action="append", metavar="APP",
                    help="after the --app apps, also seed APP without --reset (repeatable; render passes "
                         "seedretry.SEED_ENSURE, e.g. player_vms for the Player video)")
    sd.set_defaults(func=cmd_seed)

    sm = sub.add_parser("stack-merge", help="merge stack config fragments (apps outside the Crucible "
                        "deployment, such as GraySpace) "
                        "into the base stack config")
    sm.add_argument("base", help="the base stack config (a missing file: the built-in default)")
    sm.add_argument("fragment", nargs="*", help="fragment files (missing ones are skipped)")
    sm.add_argument("--out", required=True, help="where to write the merged config")
    sm.set_defaults(func=cmd_stack_merge)

    lo = sub.add_parser("locate", help="map an output time (mm:ss) to scene, take, beat and source time")
    lo.add_argument("video", help="video id, or a path to a timeline.json")
    lo.add_argument("time", help="mm:ss[.fff], hh:mm:ss or seconds")
    lo.add_argument("--timeline", help="timeline.json to read (default: the video's latest output or build)")
    lo.set_defaults(func=cmd_locate)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
