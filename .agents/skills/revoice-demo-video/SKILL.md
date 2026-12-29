---
name: revoice-demo-video
description: Use when a published Crucible demo video needs new narration but not new footage, such as a mispronounced name, a reworded or corrected line, or a fact fix in video.yaml or pronunciations.yaml, especially when no Crucible stack is running or the user wants only the audio swapped.
---

# Swap New Narration into a Demo Video

## Overview

`demo-videos revoice` puts new narration over the published video's picture. It needs no takes and no stack. It synthesizes only the beats whose narration changed. Where a new line is longer, it holds a frame; where a line is shorter, it drops held frames. It never re-records, and never cuts real footage. The mechanics are in [`demo-videos/README.md`](../../../demo-videos/README.md), "Swap New Narration into the Published Video". This skill covers choosing it, and checking what it did. Run the commands from `demo-videos/pipeline/`.

## Choose the Tool

| The change | Use |
| --- | --- |
| Reword a beat's `text`, or fix a name in `videos/_shared/pronunciations.yaml` | `revoice` |
| Add a beat, cut a beat (`cut: true`), or make a beat silent | `splice --scene <scene>`, from a take. `revoice` refuses these. |
| Delete or add a scene in `video.yaml` | `splice`. `revoice` refuses a `video.yaml` whose scenes aren't the base's, in its order. |
| Reorder the scenes in `video.yaml` | `recut` or `render`: they need a take of every scene, or a stack to record one. `splice` refuses a changed scene order too. |
| A line so much longer that the held frame would be a long freeze (see "Read the Report") | Shorten the line, or `splice --scene` from a take |
| The footage itself is wrong, or the app has a new release | The [`recut-demo-video`](../recut-demo-video/SKILL.md) skill |

For `splice --scene`, check first whether this machine has a take: `uv run demo-videos takes --video <id>`. If it doesn't, you have to record the scene, and that needs the stack.

## Before You Run It

- **Shared pronunciations.** Every video shares `pronunciations.yaml`. A changed entry changes every line that contains the name, in every video. Run `grep -l '<name>' ../videos/*/video.yaml` to find them, and ask whether to revoice the other videos too, so the name sounds the same everywhere.
- **The base.** The base is the published video, unless you pass `--base`. If `revoice` says the docs' `timeline.json` and the published MP4 are out of step, find the build that matches the committed timeline, and pass it as `--base`.
- **The output directory.** Each run replaces `.data/splice/<id>/`. Copy an earlier, unpublished splice aside first.

## Run It

```bash
uv run demo-videos revoice --video <id>
```

Without `--scene`, it finds every changed beat. Use `--scene` only to limit the run, or to re-synthesize beats spoken under an older narration cut.

## Read the Report

`revoice` prints one line per changed beat: `scene/beat: old s -> new s, ...`.

- **Unexpected beats.** Every beat listed should be one you meant to change. Stop on any other: often a shared pronunciation, or another author's edit to `video.yaml`.
- **`N frame(s) held`.** The picture freezes for N/30 seconds on the frame before the next beat, or before the fade-out for a scene's last beat. Any trailing hold the beat already had adds to that. In app scenes, the [QA checklist](../../../demo-videos/docs/video-qa-checklist.md) (V6) allows no freeze over 3 s. Run `python3 bin/qa-measure.py ../.data/splice/<id> <dir>`, and read the `freezes` in `qa.json`. Look at the held frame: a frozen spinner, cursor, or half-drawn page reads as a glitch. If the freeze is too long, shorten the line, or splice the scene from a take.
- **`N held frame(s) dropped`.** The picture is still continuous. Check that the beat still holds long enough to read its result.
- **`the picture is unchanged`, on a shorter line.** The beat had no trailing hold to drop, so its footage plays on in silence for the difference. Watch that stretch: a silent gap of more than a moment sounds like a mistake.

## Review

1. Diff the captions: `diff ../../docs/assets/videos/<id>/crucible-<id>.vtt ../.data/splice/<id>/crucible-<id>.vtt`. Only the changed lines' text should differ. Every other cue keeps its text; a cue after held or dropped frames moves by their length.
2. Run `scripts/check_openers.py` on `.data/splice/<id>/timeline.json`, from `demo-videos/`, as its usage says.
3. Ask the user to listen to every changed line, and to the held stretches. You can't hear the audio. A pronunciation fix isn't done until someone has heard it.
4. Fact-check any reworded claim against the app at the scene's release (its `cut_from` in the timeline), not `main`.

## Commit and Publish

Run `demo-videos/scripts/test.sh`, and commit the `video.yaml` or `pronunciations.yaml` change. Then follow the [`publish-demo-video`](../publish-demo-video/SKILL.md) skill with the build in `.data/splice/<id>/`. It stages the MP4, copies the captions, poster, and timeline into the docs, and opens the draft pull request. Don't copy the files into `docs/assets/videos/<id>/` by hand.

## Common Mistakes

| Mistake | Instead |
| --- | --- |
| Using `recut` or `render` for a wording fix | They need takes of every scene, or a stack. Use `revoice`. |
| Re-recording a scene to change one line | `revoice` keeps the approved picture. |
| Running `revoice` on one video after a shared pronunciation change | List every video with the name, and ask. |
| Accepting a long `frame(s) held` because the user is in a hurry | Measure the freeze. Over 3 s in an app scene fails QA. |
| Copying the captions and poster into the docs by hand | `demo-videos stage` copies them, with the timeline and its checksum. |
| Calling a pronunciation fixed without anyone listening | Ask the user to listen to it. |

## Related Skills

- [`recut-demo-video`](../recut-demo-video/SKILL.md): new footage for an app release, or a scene whose picture is wrong.
- [`publish-demo-video`](../publish-demo-video/SKILL.md): stage a reviewed cut and open its draft pull request. Every revoice ends there.
