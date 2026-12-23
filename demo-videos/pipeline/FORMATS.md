# Pipeline File Formats

The contract between the pipeline's stages. The recorder writes takes, the narrator writes
narration, and the assembler reads both and writes the video and its timeline. Change a
format only together with this file, and bump its `format` number if old files stop
reading correctly.

Conventions for every format here:

- **Times** are seconds as JSON numbers (floats, millisecond precision is enough). They are
  never strings, except in human-facing output such as `demo-videos locate`.
- **JSON** is `UTF-8` with no Byte Order Mark (BOM). Objects may gain new keys, and readers ignore keys they
  don't know.
- **Ids** (`video`, `scene`, `beat`) are the ids from `video.yaml`.
- `format` is an integer version per file type. It starts at `1`.

Contents:

1. [video.yaml](#1-videoyaml-input): the input, summarised
2. [The take directory](#2-take-directory)
3. [events.jsonl](#3-eventsjsonl)
4. [meta.json](#4-metajson)
5. [edits.json](#5-editsjson)
6. [Narration cache: audio.wav and marks.json](#6-narration-cache-audiowav-and-marksjson)
7. [timeline.json](#7-timelinejson)
8. [Other outputs: captions, transcript, chapters](#8-other-outputs)
9. [The stack config](#9-stack-config)
10. [Published builds: build.json, status.json, index.json](#10-published-builds)
11. [Footage fingerprints and scene reuse](#11-footage-fingerprints-and-scene-reuse)

---

## 1. `video.yaml` (Input)

`demo_videos.manifest` defines it (the data classes `Video`, `Scene` and `Beat`), and
`demo-videos validate` checks it. Its fields:

| Level | Field | Type | Notes |
| --- | --- | --- | --- |
| video | `id` | str | equals the directory name; `^_?[a-z0-9][a-z0-9-]*$` |
| | `title` | str | |
| | `voice` | str | a preset in `videos/_shared/voices.yaml` |
| | `output_name` | str | file stem of the published MP4, captions and transcript |
| | `budget_total_s` | number | at least the sum of the scenes' `budget_s` |
| | `closing` | `{text, links: [{label, url}]}`, optional, deprecated | the old closing card, appended by the assembler only when present; Revision 3 videos end with a `slides/outro.html` scene instead and have no `closing` |
| | `footer` | str, optional | one short line of small print in the footer of the title and intro slides (not on the closing card); never a "fictional company" note |
| | `seed` | list of str, optional | apps whose Brightwater seed the video needs (`seed/<app>.py` must exist); seeded with `--reset` before recording, and in the content hash (seed/README.md) |
| | `scenes` | list | at least one |
| scene | `id` | str | unique in the video; `^[a-z0-9][a-z0-9-]*$` |
| | `title` | str | the chapter title |
| | `kind` | `slide` \| `app` | |
| | `budget_s` | number | at least the estimated narration and holds, plus 2.2 s of fades |
| | `app` | str | required for `app` scenes: one of the 12 apps, or `fixture` |
| | `start_url` | str | `app` only: `/path` on the app's base URL, an `http(s)://` URL, or `fixture:<file>` under `pipeline/demo_videos/fixtures/` |
| | `script` | str | `app` only: path relative to the video directory, normally `scenes/<scene>.py` |
| | `login` | str, optional | `app` only: the seed user signed in off camera |
| | `expect` | str | `app` scenes: the end state, in prose |
| | `beats` | list | at least one |
| beat | `id` | str | unique in the scene; for `app` scenes, started by exactly one `demo.beat("<id>")` in the script |
| | `text` | str | the narration as written; empty means silent |
| | `hold_min_s` | number | the beat lasts at least this long |
| | `timelapse` | `bool` | `app` only: allow up to an 8x speed-up instead of 2x |
| | `template` | str | `slide` only, required: an HTML file relative to `videos/_shared/`, for example `slides/title.html` |
| | `vars` | mapping | `slide` only: the template's variables |
| | `allow` | list, optional | opt-outs of a Revision 3 text rule for this beat, each `{rule, reason}`: `rule` is `made-up`, `learner`, `fictional-example` or `stack-caveat` (`pipeline/demo_videos/rules.py`), `reason` is required (docs/video-authoring.md, "What the checks do") |

Slide templates take `{{name}}` placeholders, and `{{#list}}...{{/list}}` sections for lists.
The assembly task owns the template engine, and documents any changes to it in
`videos/_shared/README.md`. The variables of the standard templates are:

- `slides/entry.html`: `app` (the Crucible entry slate);
- `slides/title.html`: `app`, `logo` (a file in `slides/logos/`), `tagline`;
- `slides/intro.html`: `heading`, `bullets` (up to 3), `kicker` (optional, default "Crucible");
- `slides/outro.html`: `app` (optional, not shown); the logo and the built-in caption
  "Crucible Framework" only (`recap`, `docs_url` and other vars are ignored; validate warns);
- `slides/closing.html` (deprecated): `text`, `links` (filled from `closing`).

The templates use the SEI theme (`videos/_shared/README.md`).

Hand-written cuts for a scene go in `videos/<video>/edits/<scene>.json` (section 5).

## 2. Take Directory

A take is one recording of one app scene:

```text
<takes>/<video>/<scene>/<take-id>/
    clip.mkv        # the capture (absent in dry runs)
    events.jsonl    # every demo action, in order of completion
    meta.json       # what was recorded and the capture check
    edits.json      # optional: a copy of videos/<video>/edits/<scene>.json at record time
    fingerprint.json  # the take's footage fingerprint and its inputs (section 11)
    logs/           # diagnostics: xvfb.log, openbox.log, chromium.log, ffmpeg.log,
                    # ffmpeg-progress.txt, traceback.txt (when a script raised); not an interface
```

- `<take-id>` is `YYYYmmddTHHMMSSZ-<6 hex>` (Coordinated Universal Time (UTC) start time plus a random suffix), so takes
  sort by time.
- A take is complete when `meta.json` exists. The recorder writes it last. A directory
  without `meta.json` is an aborted take, and readers ignore it.
- `<takes>/<video>/<scene>/latest` is a symlink (relative: just the take id) to the newest
  take that has `meta.json.ok == true` and is not a dry run.
- `<takes>/<video>/<scene>/by-fingerprint/<fingerprint>` is a symlink (`../<take-id>`) to the
  take recorded for that footage fingerprint (section 11): takes are content-addressed by
  what they show, so a scene whose inputs go back to an earlier state reuses that take.
- `<takes>` is `demo-videos record --takes-dir`, else `$DEMO_VIDEOS_TAKES_DIR`, else
  `<repo>/.takes/`.
- `clip.mkv`: Matroska (MKV), H.264 (libx264 `ultrafast`, Constant Rate Factor (CRF) 18), 1920x1080, constant 30 fps, no
  audio. Its first frame is time 0 for every timestamp in the take.

## 3. `events.jsonl`

JSON Lines: one object per line, one line per action, appended as each action finishes.
**Readers sort by `(t_start, seq)`.** Actions in `setup` happen before the capture starts,
and are not logged.

```json
{"seq": 0, "t_start": 0.000, "t_end": 0.000, "beat": "overview", "action": "beat", "detail": {}}
{"seq": 1, "t_start": 0.012, "t_end": 1.431, "beat": "overview", "action": "hover", "detail": {"target": "role=list[name=\"Log entries\"]", "x": 702, "y": 388, "dwell_s": 0.6}}
{"seq": 2, "t_start": 2.440, "t_end": 2.440, "beat": "add-entry", "action": "beat", "detail": {}}
{"seq": 3, "t_start": 2.441, "t_end": 5.902, "beat": "add-entry", "action": "type", "detail": {"target": "label=Entry", "x": 1500, "y": 455, "chars": 38, "text": "Hot strip mill moved to manual control"}}
{"seq": 4, "t_start": 5.903, "t_end": 6.800, "beat": "add-entry", "action": "click", "detail": {"target": "role=button[name=\"Add entry\"]", "x": 1380, "y": 690, "submits": true, "skipped": false}}
{"seq": 6, "t_start": 6.801, "t_end": 9.410, "beat": "result", "action": "keep", "detail": {}}
```

| Field | Type | Meaning |
| --- | --- | --- |
| `seq` | int | order of the action's **start**, from 0 and without gaps across the take |
| `t_start` | float | seconds from the first frame of `clip.mkv` (in dry runs, from the start of `run`) |
| `t_end` | float | when the action finished; `t_end >= t_start` |
| `beat` | str \| null | the beat in progress when the action started; `null` before the first `beat()` |
| `action` | str | see below |
| `detail` | object | action-specific, see below; `{}` when there is nothing to add |

Values of `action`:

| `action` | Logged when | `detail` |
| --- | --- | --- |
| `beat` | `demo.beat(id)`; `t_start == t_end`. The event's `beat` is the new beat | `{}` |
| `click` | a click | `target`, `x`, `y`, `submits`, `skipped` (true in a dry run with `submits`), `button`, `double` |
| `hover` | a hover | `target`, `x`, `y`, `dwell_s` |
| `move` | a cursor move | `target` (or null), `x`, `y` |
| `type` | typing | `target` (or null), `x`, `y`, `chars`; plus `text`, unless `secret`, where it is `"redacted": true` |
| `key` | a key press | `keys` |
| `scroll` | a scroll | `target`, `dy` (pixels, positive is down), `to` (target or null), `ticks` (only for `ticks=`: wheel clicks, positive is down) |
| `drag` | a drag | `source`, `dest`, `from: [x, y]`, `to: [x, y]`, `submits`, `skipped` |
| `pause` | `demo.pause` | `seconds` |
| `wait` | `demo.wait` | `condition`, `state`, `waited_s` |
| `expect` | `demo.expect` | `target`, `text`, `count`, `visible`, `ok` |
| `new_page` | `demo.new_page` | `url` (a path, with no host: stack hostnames stay out of logs) |
| `hidden` | the end of a `hidden()` span; `t_start`/`t_end` are the span | `{}` |
| `keep` | the end of a `keep()` span; `t_start`/`t_end` are the span | `{}` |
| `fail` | the take failed (`TakeFailed`) | `message`, `failed_action` (that action's `seq`) |

- `x`, `y` are screen coordinates in **device pixels** (0-1919, 0-1079), the point the
  cursor went to.
- `target` is a short readable description of the locator, such as Playwright's
  `str(locator)` with the page prefix removed.
- Spans may nest (a `keep` inside a `hidden` has no effect). They never cross the end of `run`.
- The last beat ends at `meta.json.duration_s`.

## 4. `meta.json`

```json
{
  "format": 1,
  "video": "_selftest",
  "scene": "shift-log",
  "take_id": "20261201T211500Z-3fa9c1",
  "created": "2026-12-01T21:15:00Z",
  "dry_run": false,
  "ok": true,
  "error": null,
  "git_commit": "6d051bb...",
  "pipeline_version": "0.1.0",
  "script_sha256": "...",
  "manifest_sha256": "...",
  "login": null,
  "start_url": "fixture:selftest/index.html",
  "duration_s": 9.41,
  "screen": {"width": 1920, "height": 1080, "fps": 30, "device_scale_factor": 1.25},
  "chromium": {"version": "131.0.6778.33", "flags": ["--kiosk", "--window-size=1920,1080"]},
  "capture": {
    "frames": 282,
    "frames_expected": 282,
    "duplicated": 0,
    "dropped": 0,
    "check_ok": true,
    "messages": []
  }
}
```

- `ok` is true when `run` finished without `TakeFailed` and (unless `dry_run`) the capture
  check passed. `error` holds the failure message otherwise.
- `duration_s` is the length of `clip.mkv`. In dry runs it is the time `run` took.
- `script_sha256` and `manifest_sha256` hash the scene script and the scene's entry in
  `video.yaml` (canonical JSON), for the record. `footage_fingerprint` is the scene's footage
  fingerprint as the take started (section 11; null if it couldn't be computed): what the
  render uses to decide whether a scene needs a new take.
- `capture.frames_expected` is `round(duration_s * 30)`. The check fails when `frames` is
  more than 1% off, when `duplicated` or `dropped` is above 0 (from ffmpeg's `dup=`/`drop=`
  stats), or when the size is not 1920x1080. `capture` is `null` in dry runs.
- `chromium.flags` omits host-resolver rules and hostnames.
- `apps` lists, for every repository behind the scene's apps (section 12), the clone's HEAD
  as the take started: `{"Caster.Ui": {"tag": "3.10.0", "commit": "<sha>", "released": true}}`
  (`tag` is null when HEAD isn't the pin). `draft` is true for a take recorded with
  `record --unreleased` from clones that aren't at their pins, a build older than its
  checkout (section 12, `built`) or an app with no pins in `releases.yaml`. Without
  `--unreleased` the recorder refuses all three. A draft is never linked to its fingerprint, so
  `recut` and `takes` don't count it; `assemble` and `splice` still use a scene's `latest`
  take, and `scripts/check_markers.py` keeps drafts out of the committed timelines. A scene on
  a fixture page has no apps. Takes from before 2026-12-22 have neither key.
- `capture.wall_s` is the wall-clock time from the first frame to the stop request. The
  check also fails when `frames` is more than 1% (at least 10 frames) off `wall_s * 30`,
  which catches a capture whose timestamps drifted. `record_s` is how long the whole take
  took to record, setup included. Both are informational additions.

## 5. `edits.json`

Written by people after review. The source of truth is `videos/<video>/edits/<scene>.json`,
in git. The recorder copies it into each new take. Times are **relative to the start of the
named beat** in source (take) time, so they still roughly apply after a re-record.

```json
{
  "format": 1,
  "cuts": [
    {"beat": "add-entry", "start": 1.20, "end": 2.05, "reason": "cursor hesitates"}
  ],
  "holds": [
    {"beat": "result", "at": 0.80, "duration_s": 1.5, "reason": "let the new row be read"}
  ]
}
```

- `cuts`: source footage from `start` to `end` (beat-relative, `end > start`) is removed,
  in the same way as a `hidden` span (it is joined with an xfade).
- `holds`: insert a still of the frame at `at` (beat-relative) for `duration_s`.
- Both lists are optional. An entry whose beat isn't in the take is a warning, not an error.
- `demo-videos locate` prints beat-relative times (`beat_offset_s`) ready to paste here.

## 6. Narration Cache: `audio.wav` and `marks.json`

One entry per distinct narrated text. `<cache>` is the pipeline's cache root
(`$DEMO_VIDEOS_CACHE`, default `~/.cache/demo-videos`), and is the
`cache_dir` argument of `narrate_beat`:

```text
<cache>/tts/<key[0:2]>/<key>/
    audio.wav      # PCM s16le, mono, 24000 Hz, post chain applied, sentence pauses included
    marks.json
```

`key` is the lowercase hex
`sha256(engine | voice | speed | spoken text | engine version | post chain | pronunciations)`,
joined with `|`, where:

- `speed` is formatted with `repr(float)`;
- `post chain` is the filters of the preset, joined with `,`;
- `pronunciations` is the sha256 of the canonical JSON (`{written: spoken}`) of the table
  entries whose written form occurs in the beat's text outside inline phoneme markup, on word
  boundaries (`PronunciationTable.digest_for`), so a pronunciation change re-voices only the
  beats it can touch. On a miss the narrator also looks for the entry under the key the same
  spoken text had with a whole-table digest of `narrate.LEGACY_TABLE_DIGESTS` (the keys before
  2026-12-03), and uses it as it is: the spoken text fixes the audio, and keeping its key keeps
  the assembler's per-scene cache too;
- `spoken text` is the beat's spoken sentences after the rewrites, joined with `\n` (so a
  change in how the text splits is a new entry).

`engine version` is `kokoro-<package version>@<weights revision, 12 hex>/cut<N>+<options>`, where
`<N>` is `prosody.CUT_REVISION` (how the worker cuts a chunk into sentences) and
`<options>` lists every enabled prosody option with its values, in a fixed order:
`kokoro-0.9.4@f3ff3571791e/cut3+passage(510),lead_in(Okay.),lead_words(3),style_len(250),sentence_pause_ms(120),comma_ms(120),phrase_stretch(1.25),onset_pitch(0.35,0.72)`.
Changing an option, its value, the cut revision or the weights revision invalidates the cache.

The narrator writes an entry into a temporary directory and renames it into place, so a
directory that exists is complete.

### `marks.json`

```json
{
  "format": 1,
  "cache_key": "9c1e...",
  "engine": "kokoro",
  "engine_version": "kokoro-0.9.4@f3ff3571791e/cut3+passage(510),lead_in(Okay.),style_len(250)",
  "voice": "am_puck",
  "speed": 1.25,
  "sample_rate": 24000,
  "audio": "audio.wav",
  "duration_s": 6.84,
  "sentences": [
    {"index": 0, "start_s": 0.00, "end_s": 3.71, "text": "The page is a shift log for the fictional Brightwater Steel Works.", "spoken": "The page is a shift log for the fictional Brightwater Steel Works."},
    {"index": 1, "start_s": 3.83, "end_s": 6.72, "text": "It lists the morning's entries, newest at the bottom.", "spoken": "It lists the morning's entries, newest at the bottom."}
  ],
  "skipped_options": []
}
```

- `start_s`/`end_s` are positions in `audio.wav`, the speech without the pause that follows.
  Sentences are in order and don't overlap. `duration_s >= sentences[-1].end_s`.
- `text` is the written sentence (captions and transcript), and `spoken` is what was
  synthesized.
- `skipped_options` names enabled prosody options that the engine couldn't apply (none, for
  Kokoro).
- Optional keys: `synth_s`, the engine's synthesis time for the entry.
- Silent beats have no cache entry. `Narration.audio` is `None`.

## 7. `timeline.json`

Written by the assembler next to the MP4. It maps every output time to its source.

```json
{
  "format": 1,
  "video": "_selftest",
  "output": "demo-videos-selftest.mp4",
  "duration_s": 41.27,
  "fps": 30,
  "scenes": [
    {"scene": "title", "kind": "slide", "title": "Title", "take": null, "out_start": 0.0, "out_end": 6.1},
    {"scene": "shift-log", "kind": "app", "title": "Adding a shift log entry", "take": "20261201T211500Z-3fa9c1", "out_start": 6.1, "out_end": 33.9},
    {"scene": "closing", "kind": "closing", "title": "Closing", "take": null, "out_start": 33.9, "out_end": 41.27}
  ],
  "segments": [
    {"out_start": 6.1, "out_end": 6.9, "scene": "shift-log", "beat": null, "kind": "fade", "take": null, "src_start": null, "src_end": null, "speed": null},
    {"out_start": 6.9, "out_end": 12.3, "scene": "shift-log", "beat": "overview", "kind": "footage", "take": "20261201T211500Z-3fa9c1", "src_start": 0.0, "src_end": 6.48, "speed": 1.2, "beat_src_start": 0.0},
    {"out_start": 12.3, "out_end": 13.1, "scene": "shift-log", "beat": "overview", "kind": "hold", "take": "20261201T211500Z-3fa9c1", "src_start": 6.48, "src_end": 6.48, "speed": 0, "beat_src_start": 0.0}
  ],
  "narration": [
    {"scene": "shift-log", "beat": "overview", "out_start": 7.5, "cache_key": "9c1e...", "duration_s": 6.84}
  ],
  "warnings": ["shift-log/add-entry: footage needs 2.6x, clamped to 2x"]
}
```

- `scenes` cover `[0, duration_s)` without gaps, in order. The old closing card (only for videos
  that still have `closing`) is the scene `closing` with `kind: "closing"`, and chapters
  follow `scenes`.
- `segments` cover each scene's span without gaps, in order. Values of `kind`:
  - `footage`: take footage played at `speed`;
  - `hold`: a still of `src_start`, or the last frame for padding (`speed: 0`);
  - `slide`: a rendered slide clip (`take: null`, with `src_*` in the slide clip's time);
  - `fade`: a fade or xfade with no single source.
- For `footage`, `src = src_start + (t - out_start) * speed`.
- `beat_src_start` is the beat's start in source time, so
  `beat_offset_s = src - beat_src_start` (section 5).
- `narration[].out_start` is where that beat's `audio.wav` starts in the output.
- `demo-videos locate <video> mm:ss` reads the newest of these copies of this file (by
  modification time): `.data/out/<video>/` (assemble, recut), `.data/splice/<video>/` (splice,
  revoice), render's `<video>/latest/` (under `$DEMO_VIDEOS_PUBLISHED`, default
  `.data/published/`), and the committed `docs/assets/videos/<video>/timeline.json`.
  `--timeline` names one.
- `demo-videos splice` (`demo_videos/splice.py`) writes the same file, with the entries of each
  reused scene copied from the base build's timeline.json and shifted to the scene's new start,
  and one more key, `splice`: `base` (the `cmu-sei/crucible` release URL of the base MP4, or only its filename: never a local path or another download address),
  `base_sha256` (of the base MP4), `fresh` (the re-assembled scene ids), `reused` (scene id ->
  `copy` when its video is the base's packets, `encode` when it was re-encoded, or `revoice`)
  and `dropped` (the base's scene ids that video.yaml no longer has, cut from the output).
- `demo-videos revoice` (`demo_videos/revoice.py`) writes it the same way. A revoiced scene's
  segments and narration entries are the base's with frames held or dropped
  (`revoice.plan_scene`: a held stretch is a `hold` segment), and `splice` has one more key,
  `revoice` (scene id -> the beats given new narration).
- **Release markers** (`demo_videos.markers`): each app scene has `cut_from`, the app releases
  its footage shows: `{"<Repo>": {"tag", "commit"}}` from its take's release pins (section 12;
  the take's `fingerprint.json`), `{"<Repo>": {"tag"}, "source": "..."}` for footage from a
  stack known only by its config (the original Kubernetes stack's image tags),
  `{"draft": true, ...}` for a take recorded with `record --unreleased`, or `{"legacy": true}`
  when the versions are unknown (takes and bases from before 2026-12-22). `splice` keeps a
  reused scene's `cut_from` from its base. A base scene without one gets its take's (the take
  the base names, when it is still in the takes directory), else `legacy`. A legacy scene is
  fine in a local preview, but `stage` refuses it, and `scripts/check_markers.py` fails on it:
  footage of unknown origin is never published. Both refuse a missing `cut_from` the same way,
  and one that names no repository with a `tag` (`markers.cut_from_problems`). The top
  level has `cut_from` (`{"<Repo>": ["<tag>", ...]}`, every release any scene shows, newest
  first) and `released` (false when any scene is a draft). The docs pages show them
  (`hooks/demo_video_versions.py`), and `scripts/check_markers.py` checks the committed copies.
- **The MP4's checksum** (committed copies only): `demo-videos stage` (`demo_videos/stage.py`)
  adds a top-level `mp4`, `{"sha256": "<64 hex>", "size": <bytes>}`, to the `timeline.json` it
  copies into `docs/assets/videos/<id>/`. The MP4 with that SHA-256 is in the library release
  (`demo-videos-library`) as `crucible-<id>-<sha12>.mp4`; `scripts/attach_videos.py` copies it
  onto each docs release, and `splice`, `revoice` check a downloaded base against it. Build
  outputs don't have the key, and readers treat it as optional.
- **The poster's frame** (committed copies only): `demo-videos stage` also adds a top-level
  `poster`, `{"scene": "<id>", "beat": "<id>", "t": <s>, "sha256": "<64 hex>"}`. `scene` and
  `beat` are the video's title card (`Video.title_beat`: its one `slides/title.html` beat,
  else its one `slides/platform-entry.html` beat), `t` is `poster.poster_time` of that beat
  (its middle, after the scene's fade-in), and `sha256` is that of the `poster.jpg` that
  `stage` extracted from the MP4 at `t` and copied beside the timeline.
  `scripts/check_posters.py` checks all four against the committed files (docs/video-authoring.md,
  Revision 3 rule 5).

## 8. Other Outputs

Next to the MP4, `<output_name>` plus:

- `.srt` (SubRip Text (SRT)) and `.vtt` (Web Video Text Tracks (VTT)): cues from the sentence marks, placed with `narration[].out_start`. A cue
  has at most 2 lines of 42 characters. Long sentences are split into consecutive cues at
  word boundaries, with their time shared out by characters. A sentence's last cue stays up
  0.4 s after the speech unless the next cue starts sooner. Cues are in order and never
  overlap. The VTT starts with `WEBVTT`, and uses `.` for milliseconds (SRT uses `,`).
- `.md`: the transcript. `# <video title>`, then `## <scene title>` per scene, then one
  paragraph per narrated beat (the written text).
- `.chapters.txt`: FFMETADATA1, one `[CHAPTER]` per entry in `timeline.scenes`
  (`TIMEBASE=1/1000`, `START`, `END`, `title=` the scene title).
- `.mp4`: H.264 High, yuv420p, 30 fps, 1920x1080, with Advanced Audio Coding (AAC) LC at 160 kbit/s, 48 kHz stereo. It
  has a `mov_text` subtitle track (language `eng`) whose `tkhd` enabled flag is off, carries
  the chapters, and has `+faststart`.

## 9. Stack Config

YAML, read by the recorder (`demo_videos.stack`): `demo-videos record --stack-config <file>`,
else `$DEMO_VIDEOS_STACK_CONFIG`, else a built-in default that serves only the bundled
fixtures. `deploy/stack/stack.example.yaml` is an example for an existing Crucible deployment
(`deploy/README.md`). Every
key is optional; the `fixture` app is always defined.

```yaml
format: 1
source_root: /mnt/data/crucible                # optional: the app clones (releases.yaml paths
                                               # are relative to it; relative to this file if
                                               # relative); $DEMO_VIDEOS_SOURCE_ROOT overrides
chromium:
  flags: []                                    # extra Chromium flags, each starting with --
  host_resolver_rules: "MAP *.crucible.internal 127.0.0.1"   # optional: for names DNS can't resolve
  insecure_origins_as_secure:                  # so OIDC PKCE (crypto.subtle) works over http
    - http://player.crucible.internal
    - http://keycloak.crucible.internal
keycloak:
  url: http://keycloak.crucible.internal       # pages under this URL are "on Keycloak"
  realm: crucible
  ca_file: null                                # optional: a CA bundle the seed trusts for
                                               #   Keycloak (relative to this file)
  verify_tls: true                             # false: the seed skips TLS verification (a
                                               #   self-signed stack on your own machine only)
apps:
  player:
    base_url: http://player.crucible.internal  # start_url "/path" is relative to this
    client: player-ui                          # the OIDC client (used in login_url)
    login_path: /                              # opened to start the sign-in (default /)
    login_url: null                            # or a template: {keycloak} {realm} {client}
                                               #   {base_url} {redirect_uri}
    login_click: null                          # or a Playwright selector clicked to start the
                                               #   sign-in (an app that shows a landing page
                                               #   with a "Log in" button instead of redirecting)
    vars: {}                                   # merged into the scene script's `vars`;
                                               #   `api_url` is the app's API (demo-videos seed)
users:
  passwords_file: passwords.yaml               # a mapping user: password, next to this file
  password_env_prefix: DEMO_VIDEOS_PASSWORD_   # $DEMO_VIDEOS_PASSWORD_SOC_1 for user soc-1
  usernames: {}                                # optional: seed user -> Keycloak username, for a
                                               #   realm that already has a user of that name
                                               #   (deploy/stack/aspire.yaml: admin: exercise-admin)
```

- **Fragments.** An app that isn't part of the Crucible deployment (GraySpace:
  `deploy/stack/grayspace.example.yaml`) ships a fragment, which `demo-videos stack-merge --out
  <file> <base> <fragment>...` (`demo_videos/stackmerge.py`) merges into the base config; record
  with the merged file. A relative `users.passwords_file` stays relative to the base file. A fragment may only add `apps`
  (a name the base has is an error) and `chromium.insecure_origins_as_secure` entries, so it
  can't change how another app is recorded; only its app's scenes hash it (section 11).
- A URL starting with `fixture:` means the recorder's local fixture server, which serves
  `pipeline/demo_videos/fixtures/` on 127.0.0.1.
- Passwords are looked up in the environment first, then in `passwords_file` (a relative path is
  relative to the stack config file). They never go in this file or in git.
- The recorder types a password only into a sign-in form in `keycloak.realm` on
  `keycloak.url`: the same scheme, host and port (`:443` or `:80` spelled out or not), and a
  path under `<its path>/realms/<realm>/`. A form anywhere else, another realm on the same
  Keycloak included, fails the sign-in (`login.LoginFailed`) before anything is filled in.
- The host-resolver rules and insecure origins become Chromium flags, which meta.json leaves
  out. Kiosk mode hides the URL bar, so the stack's hostnames don't appear on camera.
- **Usernames.** Seed users keep their seed names everywhere else: in `passwords_file`, the
  password environment variables, a scene's `login:`, and their fixed ids (`seed/ids.py`).
  Only the sign-in form and the seed's password grant use the `usernames` name.
  `StackConfig.frame_selector(app)` is the selector of the inline frame that shows `app`, from its
  `base_url`, so scenes find embedded apps on any stack.
- Scene scripts get in `vars`: `video`, `scene`, `app`, `user` (the `login` user),
  `base_url` and `start_url` (resolved), `dry_run`, `stack` (the parsed config), plus the
  app's `vars`.

## 10. Published Builds

Written by `demo-videos render` (`demo_videos.render`) under `<published>` =
`$DEMO_VIDEOS_PUBLISHED`, else `$DEMO_VIDEOS_DATA/published` (default `<root>/.data/published`).
`index.html` there is a local page of every build (`demo_videos.site`), to open in a browser.

```text
<published>/
  index.json  index.html          # regenerated after every status change
  <video>/
    latest -> <hash>              # symlink to the newest build whose state is done
    <hash>/
      status.json                 # always present, from the moment the build is queued
      build.log  [build.log.prev] # every stage's output; .prev is the previous attempt's
      build.json                  # only when done
      <output_name>.mp4 .vtt .srt .md .chapters.txt  timeline.json   # only when done
```

**Content hash** (`<hash>`, 16 hex characters): sha256 over
`walkthrough-render|<build format>|<pipeline version>\n`, then for every input, in this
order, `<label>\0<size>\0<bytes>`: the files of `videos/<video>/` (label `video/<path>`), of
`videos/_shared/` (`shared/<path>`), the fixture directories the video's `fixture:` start
URLs use (`fixtures/<path>`), for a video whose scenes reuse another video's scene scripts
(`script: ../<video>/scenes/<file>.py` or a script's `REUSES`) every file of that video's
`scenes/` (`reused/<video>/scenes/<path>`), for a video with `seed:` the seed framework files
`seed/__init__.py`, `seed/core.py`, `seed/ids.py` and each listed app's `seed/<app>.py` and
`seed/<app>/` files (`seed/<path>`), `pipeline/uv.lock`, and `scenes/fingerprints`, the canonical
JSON of the video's footage fingerprints (`{scene: fingerprint}`, section 11). In place of
`videos/_shared/pronunciations.yaml`'s bytes it takes the canonical JSON of the entries the
video's narration can use (as in the narration cache key, section 6), so an entry the video
never says doesn't rebuild it. Files are sorted by path; `__pycache__` is skipped. Pipeline code
changes rebuild videos when the version or `uv.lock` changes, or when the code is one of the
recorder modules in the footage fingerprints (section 11).

**Rendering:** `render --changed` renders every video whose `<hash>/status.json` is not
`done` (never built, failed, or interrupted by a restart: those start over; the take,
narration and per-scene render caches make the rerun cheaper). `render --video <id>` always
renders. One render runs at a time (`<published>/.render.lock`). The stages are
`demo-videos seed --reset --app <app>...` (when the video has `seed:`), `record`, `narrate`
and `assemble`; the first that exits nonzero fails the build. `seed` and `record` run only
for the app scenes that need a take (section 11: no take for the scene's footage
fingerprint, or `render --rerecord`), and `record` names them (`--scene`); a narration- or
pronunciation-only change runs `narrate` and `assemble` only. `assemble` gets
`--take <scene>=<take-id>` for every app scene. After a done build, `latest` moves, the video
keeps its 3 newest builds (by `created`, plus the `latest` target), and each scene keeps its
3 newest takes, its `latest`, and every take the video's kept builds use (their
`timeline.json`); `by-fingerprint` links to pruned takes are removed.

**status.json** (`format: 1`): `video`, `title`, `hash`, `state` (`queued` | `rendering` |
`failed` | `done`), `stage` (`seed` | `record` | `narrate` | `assemble` while rendering, the failing
stage when failed, else null), `created`, `queued`, `started`, `updated`, `finished` (ISO
8601 UTC), `commit` (`{sha, subject, date}`, any may be null), `pipeline_version`,
`timings`, `error` and `log_tail` (the last 40 lines of build.log; failed only), and when
done `files`, `duration_s`, `warnings`.

**build.json** (`format: 1`, done builds only): `video`, `title`, `hash`, `commit`,
`pipeline_version`, `started`, `finished`, `timings` (`record_s`, `narrate_s`, `assemble_s`,
`total_s`; wall seconds), `duration_s` (of the MP4), `warnings` (from timeline.json),
`files` (kind -> filename: `mp4`, `vtt`, `srt`, `transcript`, `chapters`, `timeline`,
`log`), `sizes` (kind -> bytes), `scenes` (app scene id -> `{fingerprint, take, recorded}`:
its footage fingerprint, the take assembled, and whether this build recorded it) and
`recorded` (the ids this build recorded). status.json gets `scenes` and `recorded` too when done.

**index.json** (`format: 1`): `generated`, `commit`, `pipeline_version`, and `videos`, one per
`videos/*/video.yaml`. A published video no longer in the repo is left out (its builds stay
on disk), so the page stops listing it:

```json
{"id": "gallery", "title": "...", "in_repo": true, "hash": "<current content hash>",
 "state": "done", "current": {<build>}, "latest": {<build>} | null, "builds": [{<build>}, ...]}
```

A `<build>` is `hash`, `path` (`<video>/<hash>/`, relative to the published directory), `state`,
`stage`, `created`, `started`, `finished`, `commit`, `timings`, `duration_s`, `error`,
`warnings`, `files` and, for failed builds, `log_tail`. `current` is the build of the current
hash (`state: queued` with no files if it has no directory yet); `latest` is the `latest`
target, which may be an older hash while the current one renders or after it fails.

The local page (`demo_videos/site.py`) shows the videos in index.json's order, except the ids
in `site.PINNED_FIRST` (`platform`), which come first; and for the ids in `site.POSTER_LOGOS`
(`platform`: `crucible-large.svg`) its card's poster is that logo, centred on light grey in 16:9,
not the build's `poster` (which stays a download). Both live in the page code, not in video.yaml
or index.json: video.yaml is in the content hash, so a field there would re-render the video.

## 11. Footage Fingerprints and Scene Reuse

A **footage fingerprint** (`demo_videos.fingerprint`, 20 hex characters) names what an app
scene's take shows. `demo-videos render` and `demo-videos recut` record a scene only when no usable
take has its fingerprint; everything else (narration, slides, timing) is re-voiced and
re-assembled from the caches.

**Inputs**, each a label and a sha256 (`fingerprint.json` lists them):

| Label | What |
| --- | --- |
| `pipeline/version` | the pipeline version and `fingerprint.FOOTAGE_FORMAT` (bump it when recording changes in a way nothing below captures) |
| `pipeline/uv.lock` | the lock file (Playwright, so Chromium) |
| `pipeline/<module>.py` | the recorder modules, `fingerprint.RECORDER_MODULES`: `recorder`, `scene_api`, `browser`, `capture`, `cursor`, `display`, `xdo`, `login`, `events`, `seeding`, `stack` |
| `scene/id`, `scene/entry` | the video and scene id; the scene's video.yaml entry minus what only narrates or assembles it: `kind`, `app`, `start_url`, `script` (the path), `login`, `expect`, `lane`, `before`, `after`, and each beat's `id` and `cut`. Not in it: beat `text`, `hold_min_s`, `timelapse`, `template`, `vars`, `allow`, the scene's `title` and `budget_s` |
| `scene/script`, `helpers/<dir>/<_file>`, `reuses/<path>` | the scene script; every `_*` file next to it (helpers it may load); the scripts its `REUSES` names, and the `_*` files next to those |
| `video/assets/<path>`, `video/edits/<scene>.json` | the video's `assets/` (uploads) and the scene's edits (copied into the take) |
| `shared/app-css/<app>.css` | the scene app's camera CSS |
| `fixtures/<path>` | the fixture directory of a `fixture:` start URL |
| `seed/<path>` | for a video with `seed:` or app scenes: `seed/__init__.py`, `core.py`, `ids.py`, and for every app of `render.video_apps` (seed apps, scene apps, `SHARED_STATE`) `seed/<app>.py`, `seed/<app>_*.py` and `seed/<app>/`. Dot files are skipped |
| `stack/common`, `stack/<app>` | for a scene on the stack (not `fixture:`), only when the repo has a Kubernetes definition of the Crucible stack at `deploy/crucible/` (none is shipped: the recorder points at your own deployment, which is not an input, so re-record with `recut --scene` or `render --rerecord` after you upgrade an app). An app deployed with a stack config fragment (`fingerprint.EXTRA_STACKS`: `grayspace`, `deploy/grayspace/`) is `stack/<app>` of its own scenes only: its manifests, Kustomize patches (inline patch strings parsed) and fragment without `resources`; its `README.md`, `render.sh`, `make-secrets.sh` and `values.yaml` are left out |
| `app/<Repo>` | for a scene on the stack (not `fixture:`): the release pin `<tag>@<commit>` (`releases.yaml`, section 12) of every repository behind the scene's apps (`fingerprint.scene_apps`), and `app/<app>` = `unpinned` for an app `releases.yaml` doesn't list. A new pin re-records exactly the scenes that show that repository |
| `state/after` | the `after:` calls of the earlier app scenes of the video, in order: the only state a scene inherits from the ones before it (docs/video-authoring.md section 3: every `setup()` makes the rest of its starting state, so scene order alone doesn't count) |

The fingerprint is `sha256("walkthrough-footage|<FOOTAGE_FORMAT>\n" + for each label in sorted
order "<label>\0<sha256>\n")`, first 20 hex. When unsure, an input goes in: a needless
re-record costs minutes, a stale take mixes old and new screens.

**fingerprint.json** (in the take directory, written with the `by-fingerprint` link):

```json
{"format": 1, "video": "gallery", "scene": "teams", "fingerprint": "cf38ed6557349e11bca0",
 "inputs": {"scene/script": "...", "stack/gallery": "...", "...": "..."},
 "take": "20261203T152855Z-7b8027", "how": "record"}
```

`how` is `record` (the recorder linked it as the take finished; it computes the fingerprint
as the take starts). Older takes may say `bootstrap`; readers ignore the value. A take is usable when its `meta.json` says `ok`,
it isn't a dry run and `clip.mkv` is there.

**The decision** (`fingerprint.plan_scenes`): for every app scene, the take behind
`by-fingerprint/<fingerprint>` if usable, else record. `render --rerecord` (and `recut --all`)
records every scene; `recut --scene <id>` records that scene whatever its take. The build log
lists each scene: `reuse take <id>`, or `record` with the inputs that differ from its latest
take's `fingerprint.json` (`demo-videos takes` prints the same without rendering).

**Where takes live:** in the takes directory (`.takes/`, or `$DEMO_VIDEOS_TAKES_DIR`),
content-addressed as above. They are never committed: a full set is over a gigabyte of MKV that
changes with every render, so the first render of each video on a machine records every app
scene. To change a published video without its takes, `splice` or `revoice` it from its
published MP4.

**`demo-videos recut <video> [--scene <id> ...] [--all] [--plan]`** is the same decision for an
author's own takes (`--takes-dir`): it prints the plan, runs `seed --reset` for
the video's `seed:` apps if anything records (`--no-seed` skips it), `record --scene` for the
scenes that need a take, then `assemble` with every scene's take; narration comes from the
cache, so only changed lines are synthesized, and the per-scene assembly cache skips unchanged
scenes. `--plan` stops after the plan.


## 12. Release Pins: `releases.yaml`

Published videos are recorded from released app code only. `demo-videos/releases.yaml` pins
the release each repository is recorded at, and maps each stack app to its repositories
(`demo_videos.releases`):

```yaml
format: 1
apps:
  player: [Console.Ui, Player.Api, Player.Ui, Vm.Api, Vm.Ui]   # the Player view embeds the VM app
  caster: [Caster.Api, Caster.Ui]
repos:
  Caster.Ui: {github: cmu-sei/caster.ui, path: caster/caster.ui, tag: '3.10.0', commit: <sha>}
```

- `github` is the repository on GitHub; `path` is the local clone, relative to the source
  root (the stack config's `source_root`, or `$DEMO_VIDEOS_SOURCE_ROOT`).
- A pin is always a GitHub release that is neither a pre-release nor a draft.
  `demo-videos releases --check` lists each pin and the newest such release, by publish date
  (read-only `gh`); `demo-videos releases --update <Repo>=<tag>` re-pins a repository and
  refuses any other tag. Run `git fetch --tags` in a clone that doesn't have the tag yet.
- `built` (optional) is the build the app serves, relative to the clone, or absolute (`~` and
  `$VARS` expand): `dist` for a UI, `~/.cache/demo-videos-ghosts/ui` for GHOSTS
  (`deploy/ghosts/ghosts.sh build`; a different `GHOSTS_BUILD` needs this path changed). The
  recorder refuses a scene when no file there is newer than the clone's checkout (its newest
  reflog entry): a prod UI isn't rebuilt by a restart, so delete its `dist/` and restart the
  app.
- `render` and `recut` run the same checks for every scene they will record before they
  seed (`recorder.release_preflight`), so a clone off its pin, or a stale build, stops them
  before any demo data is reset. The recorder still checks each scene as it starts.
- A change to a repository counts as **shipping** unless every changed file is CI
  (`.github/**`), a test (`*.spec.ts`, `*.test.*`, `test/`, `tests/`, `*.Tests/`) or Markdown
  outside the directories an app serves (`src`, `assets`, `wwwroot`, `public`, `static`)
  (`releases.shipping_changes`).
