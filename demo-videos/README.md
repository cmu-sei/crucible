# Crucible Demo Videos as Code

This directory holds the pipeline that makes the short demo videos of the Crucible applications in this documentation. Each video is defined as code: a manifest (`videos/<id>/video.yaml`) with the narration text, and scene scripts that drive a real browser against a Crucible stack. The pipeline records the browser, voices the narration with the Kokoro text to speech model, and assembles an MP4 with captions, chapters, and a transcript.

You can regenerate every video, or re-cut a single scene, on a laptop or server with no Graphics Processing Unit (GPU). MkDocs doesn't publish this directory; it lives outside `docs/`.

## Overview

The pipeline has four stages. Each one caches its work, so a change redoes only what it touches.

1. **Seed:** `demo-videos seed` loads the fictional Brightwater Steel Works scenario into the stack's apps through their APIs, so every recording starts from the same state.
2. **Record:** `demo-videos record` films each app scene into a *take*: Chromium in kiosk mode on a virtual X display (Xvfb), real cursor and keyboard input, and an ffmpeg capture at 1920 x 1080 and 30 frames per second.
3. **Narrate:** `demo-videos narrate` synthesizes every narration beat with Kokoro-82M on CPU, and caches the audio by its text.
4. **Assemble:** `demo-videos assemble` cuts each take to its narration, renders the title and intro slides, and writes the MP4, captions, transcript, chapters, and `timeline.json`.

`demo-videos render` runs all four for a video and publishes the build. `demo-videos recut` re-records only the scenes that need it, then re-assembles.

| Path | What it is |
| --- | --- |
| `pipeline/` | The Python package `demo_videos` (uv, Python 3.12): command line, recorder, narrator, assembler, and tests |
| `pipeline/FORMATS.md` | The file formats the stages share: takes, edits, the narration cache, the timeline, and the stack config |
| `videos/<id>/` | One directory per video: `video.yaml`, `scenes/*.py`, and optional `edits/<scene>.json` and `assets/` |
| `videos/_shared/` | Voices, pronunciations, slide templates, the SEI theme, and fonts |
| `seed/` | The Brightwater seed, one module per app ([`seed/README.md`](seed/README.md)) |
| `deploy/` | Pointing at a Crucible stack, the seed users, GraySpace, and the optional GPU narration server ([`deploy/README.md`](deploy/README.md)) |
| `caster/alpine-vm/` | The Terraform of Caster's optional Proxmox demo project |
| `docs/` | For authors: the scenario, the storyboards, the [authoring guide](docs/video-authoring.md), and the [QA checklist](docs/video-qa-checklist.md) |
| `scripts/` | `test.sh` (the local checks) and `check_narration.py` (the narration style check) |

## Agent Skills

Coding agents (any agent that reads `AGENTS.md` and `SKILL.md` files) have three skills for this work, in [`.agents/skills/`](../.agents/skills/):

| Skill | Use it to |
| --- | --- |
| [`recut-demo-video`](../.agents/skills/recut-demo-video/SKILL.md) | Re-cut a video for a new app release: find the scenes the release changes, record only those, and splice them in |
| [`revoice-demo-video`](../.agents/skills/revoice-demo-video/SKILL.md) | Swap new narration into a published video, with no new footage |
| [`publish-demo-video`](../.agents/skills/publish-demo-video/SKILL.md) | Stage a reviewed cut, commit it, and open the draft pull request that publishes it |

The skills hand off to each other, and each one links to the sections of this README that it relies on.

## Prerequisites

- Linux, x86-64. The recorder needs an X server, so macOS and Windows need a Linux VM or container. Ubuntu 24.04 is the tested system; the Playwright image `mcr.microsoft.com/playwright/python:v1.65.2-noble` works as is.
- Python 3.12, with `venv`.
- [uv](https://docs.astral.sh/uv/), the Python package manager.
- For recording and assembly: ffmpeg, Xvfb, Openbox, xdotool, and Playwright's Chromium. `pipeline/bin/install-runtime.sh` installs them (it needs root or `sudo` for apt).
- For narration: about 1 GB of disk for the Kokoro virtual environment (CPU torch and spaCy) and its model weights, downloaded on first use.
- About 4 CPU cores and 8 GB of memory are comfortable. Narration on 2 cores runs at about 0.7 times real time.
- To record the Crucible videos: a Crucible stack you can reach and add users to. The bundled self-test needs no stack.

## Quick Start on CPU

These steps install everything and make the bundled self-test video, a title card and one scene against a page that ships with the pipeline. No Crucible stack is involved.

1. Install uv, if you don't have it:

    ```bash
    curl -LsSf https://astral.sh/uv/install.sh | sh
    ```

2. Create the pipeline's environment, and run the fast tests:

    ```bash
    cd demo-videos/pipeline
    uv sync
    uv run pytest -m "not media and not live"
    uv run demo-videos validate --strict
    ```

3. Install the recording runtime: the apt packages, then Playwright's Chromium and its system libraries:

    ```bash
    bin/install-runtime.sh
    ```

4. Install Kokoro on CPU, in its own virtual environment under `~/.cache/demo-videos/kokoro-venv`:

    ```bash
    bin/install-kokoro.sh
    ```

5. Narrate, record, and assemble the self-test:

    ```bash
    uv run demo-videos narrate --video tests/fixtures/_selftest
    uv run --extra record demo-videos record --video tests/fixtures/_selftest --scene shift-log
    uv run --extra record demo-videos assemble --video tests/fixtures/_selftest
    ```

The MP4 is `demo-videos/.data/out/_selftest/demo-videos-selftest.mp4`. The first narration loads the model (about 10 seconds) and downloads the weights; later runs come from the cache.

To try assembly without the recorder or Kokoro, use generated inputs: `uv run --extra record demo-videos assemble --video tests/fixtures/synthetic --synthetic-takes --fake-narration`.

Run the commands in this guide from `demo-videos/pipeline/`, as above. `uv run` finds the repository from there; `--video` takes a video id, or a path to a video directory.

## Point at a Crucible Stack and Seed It

The Crucible videos record against an existing Crucible deployment. [`deploy/README.md`](deploy/README.md) has the details. In short:

1. Copy `deploy/stack/stack.example.yaml` to `deploy/stack/stack.yaml`, and fill in your URLs, Keycloak realm, and OIDC clients.
2. Create the nine seed users at their fixed ids with `deploy/stack/seed-users.py`, and import them into your Keycloak realm.
3. Export the stack config, and seed:

    ```bash
    export DEMO_VIDEOS_STACK_CONFIG=$PWD/../deploy/stack/stack.yaml
    uv run demo-videos seed
    ```

To record on the local Aspire stack of the `crucible-development` dev container instead, use `deploy/stack/aspire.yaml` and run `deploy/stack/aspire-setup.py` once ([`deploy/README.md`](deploy/README.md#record-on-the-aspire-development-stack)).

The recorder signs in off camera, through Keycloak, as the scene's `login:` user, with the password from `$DEMO_VIDEOS_PASSWORD_<USER>` or the stack config's passwords file.

## Record at an App Release

Published videos are recorded from released app code only. `releases.yaml` pins the release of each app repository, and the recorder refuses a clone that isn't at its pin, or a build older than its checkout ([`pipeline/FORMATS.md`](pipeline/FORMATS.md), section 12). `render` and `recut` check that for every scene they will record before they reset any demo data. Each scene's take records the releases it shows, and the docs page lists them under the video. To show a new release, re-record only the scenes it changes, then splice them in. The [`recut-demo-video`](../.agents/skills/recut-demo-video/SKILL.md) skill covers deciding which scenes those are.

1. See what's new. `uv run demo-videos releases --check` lists each pin against the newest release on GitHub. Compare it with each scene's `cut_from` in `docs/assets/videos/<id>/timeline.json`, and read the release notes in between.
2. Before you change anything, write down each clone's branch and `HEAD`, and check that `git status` is clean. Back up the database of every app whose API changes version, and of every app the video's seed and scenes write to: a release's migrations change the schema, and the seed changes the data. On the Aspire stack, dump each one without printing its password:

    ```bash
    docker exec crucible-postgres sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -U "$POSTGRES_USER" -Fc <db>' \
        > ~/demo-videos-db-backups/<db>-<date>.dump
    ```

3. Pin and check out each repository that changes, from `demo-videos/pipeline/`:

    ```bash
    git -C <clone> fetch --tags
    uv run demo-videos releases --update Caster.Ui=3.11.0
    git -C <clone> switch --detach 3.11.0
    ```

4. Rebuild what runs. A restart doesn't rebuild an Aspire project: run `aspire resource <name> rebuild`, then `aspire resource <name> start` if it shows Finished. A UI in production mode serves its old `dist/`, so delete `dist/`, restart its resource, and wait until a new `dist/` exists. For GHOSTS, run `deploy/ghosts/ghosts.sh build`, then `up`. Open each app, and check that it shows the new release before you record. The recorder checks the checkouts and the UI builds, not the processes that serve them: an API still running an older build is recorded as the pinned release, so rebuild and restart every app whose checkout moved.
5. Record the scenes, one at a time, as in [Record Just That Scene](#record-just-that-scene), and check with `uv run demo-videos takes --video <id>` that each one has a new take. Then splice them into the published video, as in [Swap a Scene into the Published Video](#swap-a-scene-into-the-published-video).
6. Put the stack back, even if a recording failed. Switch each clone back to its branch, and rebuild the apps again. Stop each app's API, restore its database (drop and re-create it first when the release added migrations, since `--clean` drops only what the dump has), start the API, and check that every app answers:

    ```bash
    docker exec -i crucible-postgres sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_restore -U "$POSTGRES_USER" -d <db> --clean --if-exists' \
        < ~/demo-videos-db-backups/<db>-<date>.dump
    ```

Never record a video you'll publish with `record --unreleased`: its takes are drafts, and `stage` refuses a draft cut. `stage` also refuses a cut with an app scene whose releases are unknown: its `cut_from` is `legacy` (a take from before release markers, or of an app with no pin), missing, or names no release tag.

## Render One Whole Video

```bash
uv run --extra record demo-videos render --video gallery
```

This seeds the video's apps with `--reset`, records every app scene that has no usable take, narrates, assembles, and publishes the build. The build log streams to `.data/published/gallery/<hash>/build.log`. Before you record, a dry run of a video rehearses its scenes without capturing and without clicking anything that changes data: `uv run --extra record demo-videos record --video gallery --dry-run`.

Other forms:

- `demo-videos render --changed` renders every video whose sources changed since its last finished build.
- `demo-videos render --video gallery --rerecord` records every app scene again, even the ones with a current take.
- `demo-videos render --changed --dry-run` prints what would render, and changes nothing.
- `demo-videos render --site-only` rewrites the local page `.data/published/index.html`, which lists every build with a player, its captions, and its log.

## Re-Cut One Scene

A video is a sequence of scenes, and each scene is a sequence of *beats*: one narration line and the footage it covers. To fix a moment of a video, find the scene and beat it's in, fix that, and re-assemble. Every other scene reuses its take, and every unchanged narration line comes from the cache.

### Find the Scene

`demo-videos locate` maps a time in the video to its scene, beat, take, and source time:

```bash
uv run demo-videos locate gallery 1:23
```

It reads the newest of the video's `timeline.json` files: the `assemble` or `recut` output (`.data/out/<id>/`), the `splice` or `revoice` output (`.data/splice/<id>/`), the latest `render` build (under `$DEMO_VIDEOS_PUBLISHED`, default `.data/published/`), and the committed `docs/assets/videos/<id>/timeline.json`. It prints which file it read, and `--timeline` reads another. Its `beat_offset_s` is the time from the start of the beat in the take, the form `edits/<scene>.json` uses.

### Record Just That Scene

When the footage is wrong (a script step, a slow page, a missed click), fix `videos/<id>/scenes/<scene>.py`, then record only that scene and re-assemble:

```bash
uv run demo-videos seed --reset --app gallery     # the video's seed: apps, so the take starts from the seeded state
uv run --extra record demo-videos record --video gallery --scene teams
uv run --extra record demo-videos assemble --video gallery
```

`assemble` uses each scene's latest take, and re-encodes only the scenes whose take or narration changed (the per-scene cache in `.data/out/<id>/.work/`).

`demo-videos recut` does the same in one command, and decides what to record from each scene's footage fingerprint: a hash of everything that can change what the take shows, such as the scene's script and its entry in `video.yaml` ([`pipeline/FORMATS.md`](pipeline/FORMATS.md#11-footage-fingerprints-and-scene-reuse), section 11):

```bash
uv run --extra record demo-videos recut gallery --plan          # what it would record, and why
uv run --extra record demo-videos recut gallery --scene teams    # record this scene, reuse the rest
uv run --extra record demo-videos recut gallery                  # record only the scenes whose inputs changed
```

`recut` seeds the video's apps with `--reset` before it records (`--no-seed` skips that), and writes to `.data/out/<id>/`. Your Crucible deployment isn't one of the fingerprint's inputs, so after you upgrade an app, name its scenes with `--scene`, or use `--all`.

### Cut or Hold Footage

To remove a hesitation, or to hold a frame longer, add a cut or a hold to `videos/<id>/edits/<scene>.json`. Times are relative to the start of the beat in the take, so they still roughly apply after a re-record:

```json
{
  "format": 1,
  "cuts": [{"beat": "add-entry", "start": 1.20, "end": 2.05, "reason": "cursor hesitates"}],
  "holds": [{"beat": "result", "at": 0.80, "duration_s": 1.5, "reason": "let the new row be read"}]
}
```

The recorder copies the edits file into each new take, and the assembler reads the take's copy. An edits file is also a footage-fingerprint input, so `recut` and `render` record the scene again after you change it. To preview a change on the current take first, copy the file into it and re-assemble:

```bash
cp ../videos/gallery/edits/teams.json ../.takes/gallery/teams/latest/edits.json
uv run --extra record demo-videos assemble --video gallery
```

### Change Narration Only

To change what a beat says, edit its `text:` in `video.yaml` (or a name's entry in `videos/_shared/pronunciations.yaml`), then:

```bash
uv run --extra record demo-videos recut gallery
```

Narration text isn't a footage-fingerprint input, so the plan reuses every take. The narrator synthesizes only the changed lines, and the assembler re-encodes only the scenes whose narration changed. `demo-videos narrate --video gallery` followed by `demo-videos assemble --video gallery` does the same in two steps.

The narration cache is in `$DEMO_VIDEOS_CACHE/tts/` (default `~/.cache/demo-videos/tts/`), one entry per distinct line. An entry's key is a hash of the engine, voice, speed, the spoken text after pronunciation rewrites, the engine and model version, the audio post chain, and the pronunciation entries that can touch the line. A line whose key is in the cache is never synthesized again; `narrate` reports the hits and misses. A pronunciation change re-voices only the lines that contain the name. Deleting the cache directory is safe, and re-voices everything on the next run.

A narration change can make a beat longer than its footage. The assembler then slows the footage (at most 2 times, or 8 with `timelapse: true`), or holds the last frame, and `demo-videos validate` warns when a scene's narration no longer fits its `budget_s`.

### Swap a Scene into the Published Video

`recut` needs a take of every app scene, and the takes of the published videos stay on the machine that rendered them. `demo-videos splice` needs a take only for the scenes you name. It re-assembles those scenes, and cuts every other scene out of the published MP4:

```bash
uv run --extra record demo-videos splice --video gallery --scene title
uv run --extra record demo-videos splice --video gallery --scene title --scene teams
```

A slide scene, such as `title`, needs no Crucible stack. An app scene uses its latest take, so record it first, as in [Record Just That Scene](#record-just-that-scene).

The published video is the base by default. `splice` reads its timeline from `docs/assets/videos/<id>/timeline.json`, and downloads its MP4 once from the latest docs release into `$DEMO_VIDEOS_CACHE/published/<id>/`, checking it against the checksum in the timeline. When they don't match, the checkout and the latest release are out of step: update the checkout, or pass the matching build with `--base`. For a fork's releases, set `DEMO_VIDEOS_RELEASE_URL` or pass `--release-url`. To splice into another build, give its directory, which holds the MP4 and its `timeline.json`:

```bash
uv run --extra record demo-videos splice --video gallery --scene title --base ../.data/published/gallery/latest
```

If you splice a video again before its last splice is uploaded, the docs' `timeline.json` is ahead of the Release, and `splice` says they're out of step. Copy the last output to another directory and pass it as `--base`. The output directory is replaced on every run, so it can't be its own base.

The output goes to `.data/splice/<id>/` (`--out` changes it), with the same files as a published build: the MP4, captions, transcript, chapters, `timeline.json`, and `poster.jpg`. The video of each reused scene is a stream copy of the base, checked packet by packet. A scene that doesn't start on a key frame is re-encoded. Its captions keep their original timing, shifted to the scene's new start. Its audio is mixed again from the narration cache when every line it speaks is there, so splicing a video many times loses nothing; otherwise it's decoded from the base's audio.

`splice` stops with an error when `video.yaml` no longer matches the base. A scene the base doesn't have needs `--scene`, and the other scenes must stay in the base's order: to reorder the scenes, use `recut` or `render`. A scene you delete from `video.yaml` is cut from the output. A reused scene whose narration changed since the base build also needs `--scene`, because its footage timing follows its narration. When only the narrator's cut changed (`prosody.CUT_REVISION`) and the words didn't, splice reuses the scene with a warning: the base's audio and footage still match, but the audio is the older cut's. To re-synthesize it, name it with `--scene` (from a take), or revoice it without one, as in the next section.

### Swap New Narration into the Published Video

To fix a mispronounced word or reword a line, edit the beat's `text` in `video.yaml`, or the name in `pronunciations.yaml`, and run `demo-videos revoice`. It needs no takes and no Crucible stack, only the published video (or a `--base` build):

```bash
uv run demo-videos revoice --video gallery
uv run demo-videos revoice --video gallery --scene teams
```

`revoice` compares each beat's narration with what the base spoke, and synthesizes only the beats that changed. It keeps the base's picture: when a new line is longer than the room it had, the picture holds on the frame before the next beat starts while the extra words play. A shorter line drops frames of the beat's trailing hold, which are all the same picture, so nothing visibly cuts. It never drops footage, or shortens a beat below its `hold_min_s`; a beat with no hold ends in silence. It prints each changed beat with the frames it held or dropped. `--scene` limits the run to the named scenes, and also re-synthesizes beats that the base spoke under an older narration cut.

Only the revoiced scenes are re-encoded; every other scene is the base's video, packet for packet. The audio is mixed from the narration cache. An unchanged line whose audio isn't in the cache, or doesn't match the base's (a fresh cache, or a line synthesized on another machine), is cut from the base's audio instead, and its captions are the base's cues for that line, moved to where the line starts now. That way only the changed lines need synthesizing. The output goes where `splice` writes it, `.data/splice/<id>/`, with the same files. A change that adds, removes or silences a beat changes what the footage needs, so `revoice` stops and points you at `splice --scene` with a take. It also stops when `video.yaml` doesn't have the base's scenes in the base's order: cutting or adding a scene is a job for `splice`.

## Where Outputs Land

Git ignores all of these (`.gitignore`).

| What | Where | Override |
| --- | --- | --- |
| Takes | `demo-videos/.takes/<id>/<scene>/<take-id>/`, with a `latest` link | `--takes-dir`, `$DEMO_VIDEOS_TAKES_DIR` |
| `assemble` and `recut` output | `demo-videos/.data/out/<id>/`: `<output_name>.mp4`, `.vtt`, `.srt`, `.md` (the transcript), `.chapters.txt`, and `timeline.json` | `--out`, `$DEMO_VIDEOS_DATA` |
| Published builds from `render` | `demo-videos/.data/published/<id>/<hash>/`, with a `latest` link: the files above, plus `poster.jpg`, `build.log`, `build.json`, and `status.json`; `index.html` and `index.json` list them | `$DEMO_VIDEOS_PUBLISHED`, `$DEMO_VIDEOS_DATA` |
| Narration cache, Kokoro environment, and model weights | `~/.cache/demo-videos/`: `tts/`, `kokoro-venv/`, and `models/` | `$DEMO_VIDEOS_CACHE`, `$DEMO_VIDEOS_KOKORO_VENV`, `$DEMO_VIDEOS_KOKORO_MODELS` |

Other settings: `$DEMO_VIDEOS_TTS_THREADS` (torch threads; default, every CPU core available), `$DEMO_VIDEOS_FFMPEG` and `$DEMO_VIDEOS_FFPROBE` (the ffmpeg and ffprobe binaries every stage runs; default, the ones on `PATH`), and `$DEMO_VIDEOS_STACK_CONFIG` (the stack config).

## GPU Options

The default path never uses a GPU: Kokoro runs on CPU torch, every encode uses `libx264`, and Chromium runs with `--disable-gpu`. The one GPU option is a narration server: run `pipeline/bin/tts-gpu-start.sh` on a host with an NVIDIA GPU, or the Kubernetes Job in `deploy/jobs/tts-gpu.yaml`, and set `DEMO_VIDEOS_TTS_URL` to it. Narration then goes to the GPU while the server answers, and falls back to CPU when it doesn't. [`deploy/README.md`](deploy/README.md), "GPU Options", has the steps.

## Publish a Video to the Docs Site

Each docs release carries the demo video MP4s that match its own commit, and the site built from that commit plays them. MP4s are never committed: the repository keeps each video's captions, poster, and timeline, and the timeline records the checksum of its MP4.

| What | Where |
| --- | --- |
| The *library*: every MP4 that a committed timeline uses, named `crucible-<id>-<sha12>.mp4` (the first 12 hex digits of its SHA-256) | A draft release with the tag `demo-videos-library` in `cmu-sei/crucible`. Only people with write access can see it. It's never published, and nothing is removed from it automatically. |
| The captions, the poster (the page's thumbnail: always the video's title card), and `timeline.json`, whose `mp4` holds the MP4's SHA-256 and size and whose `poster` says which frame the poster is | `docs/assets/videos/<id>/`, committed |
| The MP4 the site plays, `crucible-<id>.mp4` | An asset of each dated docs release, such as `12.22.2026-2` |

### What CI Does

- **On a pull request:** the Check Demo Videos Are Staged workflow (`.github/workflows/demo-videos.yml`) runs `scripts/attach_videos.py --check`, which fails when a committed timeline's MP4 isn't in the library, or when a docs page embeds a video that has no committed timeline. A pull request from a fork, or inside one, can't see the library, so there the check passes with a warning: a maintainer has to stage the MP4 before the merge.
- **On every pull request, too:** the Lint and Build Docs workflow runs `scripts/check_posters.py`, which fails when a committed poster isn't its video's title card, or when a docs page embeds a video that has no poster ([video-authoring.md](docs/video-authoring.md), Revision 3 rule 5). It also runs `scripts/check_markers.py`, which fails when an app scene of a committed timeline doesn't name the app releases it shows: a draft, a `legacy` marker, or no `cut_from`.
- **On every push to `main`:** the deploy workflow creates the dated release as a draft. `scripts/attach_videos.py` then copies each video's MP4 from the library onto it as `crucible-<id>.mp4`, after checking its checksum. The workflow publishes the release, and deploys the site with every video pointing at that release. When any video's MP4 is missing, or a page embeds a video whose timeline was deleted, it lists them all, deletes the draft, and fails, and the live site stays as it was. In a fork, which has no library, the workflow publishes the release without videos, and the fork's pages play the videos of the latest `cmu-sei/crucible` release.

The pages embed `https://github.com/cmu-sei/crucible/releases/latest/download/crucible-<id>.mp4`. A MkDocs hook rewrites `latest` to the release tag when the deploy workflow sets `DOCS_RELEASE_TAG`, so `mkdocs serve` and pull request builds play the latest release's videos.

### Publish a New Cut

1. Build it: `splice` or `revoice` writes `.data/splice/<id>/`, and `render` writes `.data/published/<id>/latest/`.
2. Review it with the [QA checklist](docs/video-qa-checklist.md), and get the cut approved.
3. Stage it. This needs the `gh` command line, signed in with write access to `cmu-sei/crucible`:

    ```bash
    uv run demo-videos stage --video gallery --dry-run
    uv run demo-videos stage --video gallery
    ```

    `stage` checks the build, uploads its MP4 to the library under its checksum name, takes the poster from the MP4 at the middle of the title card, and copies the captions, the poster, and the timeline (with `mp4` and `poster`) into `docs/assets/videos/gallery/`. It reads `.data/splice/<id>/` when that exists, and otherwise the latest render; give another build with `--build DIR`. Staging the same MP4 again uploads nothing. Nothing on the live site changes until the merge.

    Without write access, you can't upload to the library. Don't edit `mp4` or `poster` in a timeline by hand, and never commit or push an MP4. Instead:

    1. Run `uv run demo-videos stage --video <id> --no-upload`. It checks the build and copies the same files into `docs/assets/videos/<id>/`, poster included, but uploads nothing and needs no `gh`.
    2. Attach the build's `<output_name>.mp4` to a release in your own fork. Mark it a pre-release, not a draft: nobody else can see a draft. The file is public there, so publish it only when you're happy for that.
    3. Open the draft pull request with those files and your other changes, and link that release in its description.
    4. A maintainer puts that MP4 in one directory with the pull request's `crucible-<id>.vtt` and `timeline.json`, and runs `stage --video <id> --build <dir>`. That uploads it, and changes no file under `docs/`. It refuses an MP4 whose SHA-256 and size aren't the ones the pull request's timeline records, so a wrong download can't replace the cut you staged.

4. Commit `docs/assets/videos/<id>/` with the changes that made the cut, such as `video.yaml`, the scene scripts, or `releases.yaml`, and open a draft pull request. Its Check Demo Videos Are Staged check confirms the MP4 is in the library.
5. After the merge, check that the new docs release has `crucible-<id>.mp4`, and that the video plays on its page.

If a deploy fails because a video's MP4 isn't in the library, every later push to `main` fails the same way until it's fixed, and the live site stays as it was. The failed run names each video:

- **Its timeline has an `mp4` checksum, but the library has no MP4 with it:** find the build whose MP4 has that SHA-256 (`sha256sum` the MP4s under `.data/`), and stage it with `--build`. Staging the right build changes no file under `docs/`. Then re-run the most recent failed deploy run, not an older one: re-running an older run would publish that older commit, and later commits would stay off the site until the next push. `gh run list --repo cmu-sei/crucible --workflow deploy.yml --branch main --limit 1` gives its id, and `gh run rerun <run-id> --repo cmu-sei/crucible --failed` re-runs it. If no build has that checksum, open a pull request that restores the video's previous files under `docs/assets/videos/<id>/`, or one that publishes a new cut.
- **Its timeline has no `mp4` (the video was never staged):** staging writes a new `timeline.json`, so a re-run alone can't fix it. On a new branch from `main`, stage the build, commit the files it copies, and open a draft pull request. Its merge starts a new deploy. Don't commit on `main` or push to it, even to unblock a deploy.

## Test Your Changes

`scripts/test.sh` runs the fast checks: the unit tests, `demo-videos validate --strict`, the narration style check, the release markers and posters of the committed timelines, the scene scripts' syntax, and the files under `deploy/`. The tests marked `media` need ffmpeg, Xvfb, Chromium, or Kokoro: `uv run --extra record pytest -m media`.

## Further Reading

- [`docs/video-authoring.md`](docs/video-authoring.md): how to write or change a video, its narration, and its scene scripts.
- [`.agents/skills/`](../.agents/skills/): the agent skills for re-cutting, revoicing, and publishing a video.
- [`docs/video-review-lessons.md`](docs/video-review-lessons.md): the kinds of mistakes reviewers found in earlier videos; check every new cut against it.
- [`docs/scenario.md`](docs/scenario.md) and [`docs/storyboards/`](docs/storyboards/README.md): the story every video shares, and each app's storyboard.
- [`pipeline/FORMATS.md`](pipeline/FORMATS.md): every file format, the content hash, and footage fingerprints.
- [`seed/README.md`](seed/README.md): what the seed creates, and how to seed a new app.
