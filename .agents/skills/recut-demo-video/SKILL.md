---
name: recut-demo-video
description: Use when a Crucible app has a new release and its demo video (or the Crucible Framework video) should show it, when asked to update, re-cut or re-record a demo video for an app version, or when `demo-videos releases --check` shows a newer release than a pin in demo-videos/releases.yaml.
---

# Re-Cut a Demo Video for an App Release

## Overview

A re-cut for a release changes only the scenes that the release changes on screen, records them at the new release, and splices them into the published video. Every other scene stays exactly as the user approved it, with its release marker unchanged. The recording borrows a shared development stack: leave it as you found it, with the same branches, builds, and data.

Mechanics live in [`demo-videos/README.md`](../../../demo-videos/README.md) ("Record at an App Release" walks through the steps below), [`demo-videos/deploy/README.md`](../../../demo-videos/deploy/README.md#record-on-the-aspire-development-stack), and [`pipeline/FORMATS.md`](../../../demo-videos/pipeline/FORMATS.md) section 12 (release pins). This skill covers the judgment around them. Run the commands from `demo-videos/pipeline/`.

For a wording or pronunciation fix with no new footage, use the [`revoice-demo-video`](../revoice-demo-video/SKILL.md) skill instead. To publish the result, use [`publish-demo-video`](../publish-demo-video/SKILL.md).

## 1. Find What Changed Since the Last Cut

1. `uv run demo-videos releases --check` lists each pin against the newest GitHub release.
2. The video's committed `docs/assets/videos/<id>/timeline.json` has a `cut_from` on every scene: the releases that scene was recorded at. Scenes can differ. Compare each scene's releases with the new one, not just the pin.
3. Read **every** release between a scene's release and the new one, not just the newest: `gh release list -R <github>` and `gh release view <tag> -R <github>`. In the clone, run `git fetch --tags`, then `git diff --stat <old-tag> <new-tag>` to see what ships.

## 2. Map Each Change to the Scenes It Shows

Write a table: one row per release change, and the scenes it changes on screen. Read the scene scripts (`videos/<id>/scenes/*.py`) and beats (`video.yaml`) to see which pages each scene shows.

| Change | Scenes to re-record |
| --- | --- |
| Theme, colors, fonts, nav, or layout used on every page | Every app scene of that app, in every video that shows the app |
| New or changed control, column, dialog, or label on a page a scene shows | That scene |
| A changed behavior that a beat's narration describes | That scene, and fact-check the line against the new tag |
| A fix or feature on a page no scene shows, CI, tests, docs, dependency bumps | None |
| API-only change | None, unless it changes what a shown page displays |

Then:

- **Other videos.** After the re-pin in step 4, `uv run demo-videos takes` lists every scene, in every video, whose takes are stale because of it. Stale isn't the same as changed: use the table, and ask the user before you re-cut another video, such as the Crucible Framework video.
- **No visible change.** When no row needs a scene, recommend not re-cutting, and leave the pin, since a re-pin makes every take of the app stale. The markers stay truthful: those scenes were cut from the older release.
- **Approved scenes.** The published cut is the one the user approved. Re-record a scene only for a release change in the table, or because the user named it. Treat any other finding, such as an automated review comment, as a question for the user, not a fix.
- **Show the user the table** and the scenes you plan to record before you touch the stack.

## 3. Check the Narration Against the New Release

For each beat in a scene you re-record, check its claims against the code at the new tag, not `main`. A changed claim is a narration edit in `video.yaml`, made before recording.

## 4. Put the Stack on the Release

Before changing anything:

- **Write down** each clone's branch and `HEAD`, and check that `git status` is clean. Stop and ask if a clone has uncommitted work.
- **Back up the databases** of the apps whose API changes version, and of every app the video's seed and scenes write to. A release's migrations change the schema, and seeds and scenes change the data. Dump each database without printing a password, for example on the Aspire stack: `docker exec crucible-postgres sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -U "$POSTGRES_USER" -Fc <db>' > ~/demo-videos-db-backups/<db>-<date>.dump`. Record the row counts of the tables you care about, so you can compare them after the restore.
- **Ask first** if anyone else uses the stack: switching versions interrupts them.

Then:

1. Run `uv run demo-videos releases --update <Repo>=<tag>` for each repository that changes.
2. Check out each tag in its clone: `git switch --detach <tag>`.
3. Rebuild what runs:
   - **APIs:** a restart doesn't rebuild an Aspire project. Run `aspire resource <name> rebuild`, then `aspire resource <name> start` if it shows Finished.
   - **User interfaces:** in production mode, a UI serves its old `dist/`. Delete `dist/`, restart the resource, and wait until a new `dist/` exists and the port answers.
   - **GHOSTS:** run `demo-videos/deploy/ghosts/ghosts.sh build`, then `up`.

   Find resource names with `aspire describe`. The recorder refuses a clone that isn't at its pin, and a `built:` directory older than the checkout. Fix the cause. Never use `--unreleased` for a video you'll publish.

## 5. Record

- **One recording at a time** against the stack, and no narration (Kokoro) or speech recognition beside it. Scenes reset seeds and advance moves, so two recordings corrupt each other.
- **Seed** the video's `seed:` apps first: `uv run demo-videos seed --reset --app <app>`. Always name the apps; a seed with no `--app` seeds every app in the stack config.
- **Cross-app state.** A scene that shows a second app shows whatever state that app is in now, such as a CITE move another video advanced. Before recording, put the second app back in the state the published cut shows.
- **Rehearse** with `record --dry-run`, then record each chosen scene: `uv run --extra record demo-videos record --video <id> --scene <scene>`.
- **Check the takes.** A failed recording can leave the old take as the latest. `uv run demo-videos takes --video <id>` should show a take from this session for every scene you recorded.

## 6. Splice

Run `uv run --extra record demo-videos splice --video <id> --scene <scene> ...` with exactly the re-recorded scenes. Splice is the default, not `recut` or `render`. It keeps every other scene's picture and audio as published, and needs no takes for them. Copy any earlier, unpublished `.data/splice/<id>/` aside first: each run replaces it. See "Swap a Scene into the Published Video" in the README for `--base` and the out-of-step error.

## 7. Review

- **Frame comparison.** Run `bin/review-material.py` on both the published MP4 and the new one, and compare the beat-start frames scene by scene. Every difference needs a cause: a release change from your table, a date, a timer, or randomized data. A difference with none is a bug to find, often another app's state, before anyone sees the cut.
- **Markers.** Run `../scripts/check_markers.py` on the new `timeline.json`. Every re-recorded scene's `cut_from` should name the new tag.
- **Openers.** After recording ends, run `../scripts/check_openers.py` (speech recognition) on the timeline, and listen to every flagged sentence.
- **QA checklist.** Go through [`docs/video-qa-checklist.md`](../../../demo-videos/docs/video-qa-checklist.md) and [`docs/video-review-lessons.md`](../../../demo-videos/docs/video-review-lessons.md).
- **User review.** The user watches the MP4 and approves it. Their approval of the earlier cut doesn't cover this one.

## 8. Put the Stack Back

Do this even if the recording failed:

1. Switch each clone back to the branch you wrote down, and check its `HEAD`.
2. Rebuild the APIs and user interfaces again, as in step 4, so the stack serves the branch code.
3. Stop the app's API. If the release added migrations, drop and re-create the database first: `--clean` drops only what the dump has. Then restore each database you dumped, for example `docker exec -i crucible-postgres sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_restore -U "$POSTGRES_USER" -d <db> --clean --if-exists' < <dump>`. Start the API, and compare the row counts.
4. Check that every app answers.

## 9. Commit the Source Changes

Run `demo-videos/scripts/test.sh`, and commit `releases.yaml` and any narration or script changes. Don't copy the build into `docs/assets/videos/<id>/` by hand: staging does that, with the MP4's checksum.

## 10. Publish

Follow the [`publish-demo-video`](../publish-demo-video/SKILL.md) skill with the build in `.data/splice/<id>/`. It stages the MP4, copies the captions, poster, and timeline into the docs, and opens the draft pull request.

## Red Flags

| Thought | Instead |
| --- | --- |
| "The release is out, so re-record the whole video" | Map changes to scenes. Re-record only the scenes the release shows. |
| "This approved scene could be better while I'm here" | Ask. Change only what the release or the user names. |
| "I'll record two videos at once to save time" | One recording at a time. It saves nothing and corrupts both. |
| "The diff is small; skip the database backup" | Migrations and seeds change data that others rely on. Dump first. |
| "`--unreleased` gets past the pin check" | It makes a draft that is never published. Fix the clone or the build. |
| "The frames differ, but probably because of the release" | Name the release change, or find the cause. |
| "The new cut is done; restore the stack later" | Restore it now, as part of the task. |

## Related Skills

- [`revoice-demo-video`](../revoice-demo-video/SKILL.md): new narration over the published picture, with no stack.
- [`publish-demo-video`](../publish-demo-video/SKILL.md): stage a reviewed cut and open its draft pull request. Every re-cut ends there.
