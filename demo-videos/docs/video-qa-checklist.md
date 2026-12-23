# Video QA Checklist

The independent quality review of a finished app video, worked out on the Gallery video. The
reviewer didn't make the video, renders it fresh, and reviews the MP4 and its sidecars as a
viewer would. Copy this list into your review notes and fill in pass or fail with evidence.
For a video under the Revision 3 rules, section 7 is part of the list, and Revision 3 wins
where an older item conflicts ([video-authoring.md](video-authoring.md), "Revision 3").
Paths are relative to the `demo-videos/` directory.

Also check the draft against [Lessons from Video Reviews](video-review-lessons.md), the mistakes reviewers found in earlier videos.

## 0. Render and Measure

1. Render `videos/<app>` from your branch against your stack
   ([video-authoring.md](video-authoring.md), section 5). **Only one render may record against
   the stack at a time.** Scenes reset the seed and advance moves, so a second recording at
   the same time corrupts both. Narration and assembly don't touch the stack.
2. Run the measurement script on the published build (`.data/published/<app>/latest/`):

   ```bash
   python3 pipeline/bin/qa-measure.py .data/published/<app>/latest /tmp/qa
   ```

   It writes `qa.json` (ffprobe, MP4 box structure, per-scene and per-beat
   European Broadcasting Union (EBU) R128 loudness, peaks, caption against narration-mark offsets, speech onsets, freezes, fast
   footage, and long holds) and `frames/` (one frame every 3 s, plus one just after the
   start and just before the end of every beat), tiled nine to a sheet in `sheets/`.
   The caption offsets need each line's sentence marks from the narration cache
   (`$DEMO_VIDEOS_CACHE`, default `~/.cache/demo-videos`; `--cache` reads another). It warns
   about every beat whose marks aren't there, and lists them in `beats_without_marks`: T8 has
   no data for those beats.
3. Also run `pipeline/bin/review-material.py` for `timings.md` and `transcript.md`.

## 1. Technical

| # | Check | How | Pass when |
| --- | --- | --- | --- |
| T1 | Resolution and frame rate | ffprobe video stream | 1920x1080, `r_frame_rate` 30/1 |
| T2 | Encoding formats | ffprobe | video `h264`, audio `aac`, subtitles `mov_text` |
| T3 | Chapters | ffprobe `-show_chapters` | one per scene (a Revision 3 video's last chapter is its outro scene; an old video's closing card is a chapter too), titles = scene titles, contiguous |
| T4 | Subtitle track disabled | `tkhd` flags of the `sbtl`/`text` track (`qa.json` `structure.tracks`) | enabled bit is 0, so players don't burn captions in by default |
| T5 | Fast start (`+faststart`) | top-level box order | `moov` before `mdat` |
| T6 | Loudness consistent | `ebur128` integrated loudness per scene and per narrated beat | spread at most 3 LU across scenes; flag any beat more than 3 LU off the median |
| T7 | No clipping | `ebur128` true peak and `astats` | true peak < -1 dBTP, sample peak < 0 dBFS |
| T8 | Captions in sync | `.vtt` cue start against the narration mark (`out_start` + sentence `start_s`) and against the detected speech onset | spot-check 5 cues spread over the video: each within +/-0.3 s; no overlapping cues; the last cue ends before the video does (old videos: before the closing card) |

## 2. Visual (Look at Every Frame)

| # | Check | Pass when |
| --- | --- | --- |
| V1 | No error banners, spinners, blank or half-loaded pages, login screens | none in any frame |
| V2 | No internal hostnames or URLs | no internal hostnames, IP addresses, or browser chrome; only the app's page |
| V3 | No real company names | every organization is from [scenario.md](scenario.md) (Brightwater ...) or the product itself (Crucible, the app's name, CMU/SEI on the slides) |
| V4 | Readable text | the text the narration points at is legible at 1280 pixels wide; no text cut off by dialog edges |
| V5 | Cursor | the pointer doesn't sit on top of the thing being read at the end of a beat (the end-of-beat frames show it) |
| V6 | Pacing | no jarring cuts (a fade or a continuous take at every scene boundary); no footage over 2x that looks frantic (`timings.md` speed, `qa.json` `speeds`); no frozen hold over 3 s in app scenes (`qa.json` `freezes`: pixel-identical frames, `freezedetect` n=2e-5; `holds`); slides holding still while narrated and the silent closing card are expected |
| V7 | Slides | SEI theme templates only ([video-authoring.md](video-authoring.md), section 9); look at the last frame of every slide beat (the entry slate, title card and outro included; old videos: the closing card): title, tagline, heading, each bullet on one line, nothing under the logo box or in the footer band, no one-word last line; no "fictional company" text anywhere; bullets have finished building in before the narration reaches them; each slide up no longer than its narration plus about 1 s, all intro slides at most 25 s in total; first app screen at most 35 s |
| V8 | No truncated UI text | the recorder ran with the default browser settings (kiosk 1920x1080, device scale 1.25, CSS viewport 1536x864: [video-authoring.md](video-authoring.md), section 7); no label, select value, option, or table cell cut off with "..." or by its container on camera; when one is, compare several scales and a laptop size to tell the recorder's settings from an app bug, and fix it with camera CSS ([video-authoring.md](video-authoring.md), section 7) |

## 3. Narration and Picture

| # | Check | Pass when |
| --- | --- | --- |
| N1 | Every beat's narration describes what's on screen at that moment | read the transcript beat by beat next to that beat's start and end frames; the thing the sentence names is visible while it's said |
| N2 | Style guide | `scripts/check_narration.py` passes (banned words) and `demo-videos validate --strict videos/<app>` passes (rules `made-up`, `learner`, `fictional-example`, `stack-caveat`); also read it aloud in your head: sentences 8-22 words, contractions, no announcing |
| N3 | Every sentence starts on its first word | `uv run --project pipeline --with faster-whisper python -I scripts/check_openers.py .data/published/<app>/latest/timeline.json` passes, or each sentence it flags sounds right when you listen to it: no sentence loses a short first word ("The", "A") or starts with a fragment of the lead or of the sentence before it; reword a line where the voice says a word wrong ([lessons](video-review-lessons.md), "Audio") |

## 4. Stands on Its Own

Each app video must make sense to a viewer who has seen none of the other videos and
doesn't know the rest of Crucible. Read the narration and slide text as that viewer.

| # | Check | Pass when |
| --- | --- | --- |
| S1 | Scenario introduced | Brightwater (or the video's example data) is introduced once, in one short line of narration, when it's first named; nothing depends on knowing the scenario's backstory; no slide, footer or closing card says the scenario is fictional (the narration line does that) |
| S2 | Other apps not needed | other Crucible apps (Player, Blueprint, CITE, ...) are mentioned only in passing, with a few words saying what each is; no step depends on them |
| S3 | Terms explained | app terms (Gallery: collection, card, exhibit, move, inject, observer) are explained the first time they're said or shown; jargon that isn't the app's own (Human Machine Interface (HMI), Security Operations Center (SOC)) is either common to the audience or explained |
| S4 | Pronunciations | every term in `videos/_shared/pronunciations.yaml` that the narration uses comes out in its spoken form: check each sentence's `spoken` text in the narration cache (`$DEMO_VIDEOS_CACHE/tts/**/marks.json`), and look for forms the table doesn't match (possessives such as "SOC's", plurals). "SOC" must come out as "sock", never spelled out |

## 5. Runtime

| # | Check | Pass when |
| --- | --- | --- |
| R1 | Total runtime | under 7:00 (hard); flag outside 3:00-5:00 |

**Platform video** (`videos/platform`, which sets `max_runtime_s: 600`): these rows replace R1
and X9, and X6/X7 read `slides/platform-entry.html` (the entry slate and title card in one).

| # | Check | Pass when |
| --- | --- | --- |
| P1 | Total runtime | under 10:00 (hard); flag outside 5:00-8:00; `demo-videos validate --strict videos/platform` has no `runtime` finding |
| P2 | Opening | the opening slides (entry, exercise, apps by phase) at most 40 s in total; first app screen within 45 s |
| P3 | Chapters | one chapter per storyboard step |
| P4 | Seeds | `seed:` in the order rule `seed-order` wants (no finding under `--strict`); a plain `demo-videos seed` after the render's seed stage reports 0 changes |

## 6. Fix, Re-Render, Re-Review

- Fix what you find in `videos/<app>/` (scene scripts, edits, timings). Change the narration
  only to fix a mismatch with the picture, and keep the style guide.
- A pipeline bug gets a fix in `pipeline/` with a unit test.
- Re-render and run the whole list again. Iterate until it's clean, or list what's left and
  why in your review notes.

## 7. Revision 3 (Every Video)

Check each item explicitly and give the evidence (frame, beat ID, log line) in your review
notes.

| # | Check | How | Pass when |
| --- | --- | --- | --- |
| X1 | No failure on screen | every frame (section 2's frames every 3 s and at beat edges) | no error, failed or "unreachable" state, red toast, spinner left running, console with no screen, or empty list that looks broken; a beat that would show one was cut or the scene ends before it |
| X2 | No stack caveats | the transcript, and `demo-videos validate --strict videos/<app>` (rule `stack-caveat`) | no `stack-caveat` finding (any `allow: stack-caveat` has a reason you agree with), and no sentence that explains away what the stack lacks ("no real hypervisor", "in a real exercise", "demo stack", "mock", "simulated VMs"); it reads like a real case |
| X3 | General narration | read the transcript as someone who'll use the app on another exercise | features are described in general terms ("the exercise VMs", "a team"); sample objects are named only where the viewer needs them to follow the screen (Gallery is exempt) |
| X4 | "Fictional", never "made-up"; "player", never "learner" | transcript, slide `vars`; rules `made-up`, `learner`, `fictional-example` (errors for every video) | the example data is "a fictional steel mill", "made-up" and "learner" appear nowhere |
| X5 | Pronunciations heard right | the `spoken` text in the narration cache (`$DEMO_VIDEOS_CACHE/tts/**/marks.json`) for every sentence that has VM, VMs, HMI, HMIs, TopoMojo, NPCs or SOC, and listening to those sentences | VM `[VM](/vˌiˈɛm/)` ("vee em" as one word, no beat between the syllables), VMs `/vˌiˈɛmz/`, HMI "H M I", HMIs "H M eyes", TopoMojo `[TopoMojo](/tˈOpOmˌOʤO/)` (`TOE-poh-moh-joh`, one word, not every syllable stressed), NPCs "N P Cees", SOC "sock"; no plural or possessive the table misses |
| X6 | Entry slate | the first frames; rule `entry-slate` | the video opens on `slides/entry.html`: the Crucible logo and "<App>, part of the Crucible framework", with this app's name |
| X7 | Title card | the frame at the end of the title beat, and the same frame at 320 pixels wide (a thumbnail); rule `title-card` | `slides/title.html` with this app's logo beside the app name and the Crucible logo in the kicker; the name on one line; the tagline on one line; recognisable as this app at thumbnail size; after `stage`, `docs/assets/videos/<app>/poster.jpg` is this frame, and `scripts/check_posters.py` passes |
| X8 | Outro | the last frames (and one at the outro's start + 0.7 s, mid-entrance); rules `outro`, `outro-text`, `closing-card` | the last scene is `slides/outro.html` with only `vars.app` (no `recap` or `docs_url`: validate warns, `--strict` fails); on screen a white full frame with the large Crucible logo centred and, below it, the built-in caption "Crucible Framework" (one lockup, the logo dominant; the caption on one line, not clipped, in Open Sans) and nothing else (no recap or other text, URL, footer, or unit mark); the logo fades and scales in over about 0.6 s, the caption a beat after it (in place by 1.25 s), then both hold still; it is sharp at 1920x1080 (look at the C's edges and the caption's letters at 1:1: no blur or stair-steps; compare it with another video's outro); its narration is one short line pointing to the Crucible documentation, ending on the logo; no old closing card after it, no `closing:` in `video.yaml` |
| X9 | Intro is short | `timings.md` | entry slate plus title card at most 15 s; with any intro slides at most 25 s; first app screen at most 35 s |
| X10 | Terms defined | transcript | each of the app's own terms is explained in a few words the first time it's said or shown (also S3) |
| X11 | Validate is clean (strict) | `demo-videos validate --strict videos/<app>` | passes: no finding of `made-up`, `learner`, `fictional-example`, `stack-caveat`, `entry-slate`, `title-card`, `outro`, `outro-text`, `closing-card`, `runtime` or `seed-order` ([video-authoring.md](video-authoring.md), "What the Checks Do"); every `allow` has a reason you agree with; no other Revision 3 warning (long title name) |

## Notes From the Gallery Video

- `freezedetect` needs a strict threshold (n=2e-5, i.e. pixel-identical frames): at its usual
  0.0008 it also counts a moving cursor on a still page as frozen. It fires on slides (their
  text builds in, then stays) and the closing card by design; count only app-scene freezes.
- Long dwells on text leave the pointer over the words being read: see "Park the cursor" in
  [video-authoring.md](video-authoring.md). The end-of-beat frames show it.
- Measure loudness over each narrated beat's own span (`narration[].out_start` +
  `duration_s`), not over the whole beat. Silence after the narration drags the integrated
  value down (the gate helps, but not entirely).
