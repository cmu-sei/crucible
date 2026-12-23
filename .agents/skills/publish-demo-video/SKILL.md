---
name: publish-demo-video
description: Use when a reviewed Crucible demo video build (from splice, revoice, or render) should go to the docs site, when asked to publish, ship, upload, or release a demo video MP4, or when a docs deploy or pull request check fails because a demo video's MP4 isn't in the library release (demo-videos-library, attach_videos.py).
---

# Publish a Demo Video to the Docs Site

## Overview

The docs site changes only when a pull request merges, and every change reaches `main` through a draft pull request that the user merges, including a fix for a failed deploy. Each docs release carries the MP4s that match its commit, copied from the *library*, a draft release in `cmu-sei/crucible` that only maintainers can see. `demo-videos stage` puts a build's MP4 in the library under its checksum, and copies its captions, poster, and timeline (with that checksum) into `docs/assets/videos/<id>/`. MP4s are never committed, and nothing is uploaded to a public release by hand.

The mechanics are in [`demo-videos/README.md`](../../../demo-videos/README.md), "Publish a Video to the Docs Site". This skill covers doing it safely. The GitHub repository is `cmu-sei/crucible`, whatever the local clone is called. Run `demo-videos` commands from `demo-videos/pipeline/`.

## Before You Stage

- **The cut is approved.** The user watched this build, the one in the directory you'll stage, after its last change. An approval of an earlier build doesn't cover a rebuild.
- **The checks passed:** the review steps of the skill that made the build ([`recut-demo-video`](../recut-demo-video/SKILL.md) or [`revoice-demo-video`](../revoice-demo-video/SKILL.md)), and `demo-videos/scripts/test.sh`.
- **You're on a branch, not `main`.** Run `git branch --show-current`. If it says `main`, create a branch before anything else.
- **Write access.** Run `gh api repos/cmu-sei/crucible --jq .permissions.push`. If it isn't `true`, follow [Without Write Access](#without-write-access).

## Stage, Commit, and Open the Pull Request

1. Check the build, and see what `stage` will do:

    ```bash
    uv run demo-videos stage --video <id> --dry-run
    ```

    It reads `.data/splice/<id>/` when that exists, and otherwise the latest render. If that isn't the approved build, pass `--build <dir>`.

2. Stage it: `uv run demo-videos stage --video <id>` (with the same `--build`). It uploads the MP4 to the library, or finds it already there, takes the poster from the MP4 at the middle of the title card, and copies the files into `docs/assets/videos/<id>/`.
3. Run `git status`. Expect the three files in `docs/assets/videos/<id>/`, plus the source changes that made the cut (`video.yaml`, scene scripts, `pronunciations.yaml`, `releases.yaml`). Nothing else, and never an `.mp4`.
4. Commit those paths by name, not with `git add -A`. Push the branch, and open the pull request as a draft:

    ```bash
    gh pr create --draft --repo cmu-sei/crucible
    ```

5. Tell the user the pull request is ready for their review. Its Check Demo Videos Are Staged check confirms the MP4 is in the library; from a fork it can only warn. Merging is theirs to do.

## After the Merge

The deploy workflow creates the dated release, attaches the MP4s, publishes it, and deploys the site. When the user tells you it merged, wait for that deploy run to finish (`gh run list --repo cmu-sei/crucible --workflow deploy.yml --branch main --limit 1`): until it does, the latest release is the previous one. Then check the result:

```bash
gh api repos/cmu-sei/crucible/releases/latest \
    --jq '.tag_name, (.assets[] | select(.name == "crucible-<id>.mp4") | .digest)'
```

The digest should be `sha256:` followed by the `mp4.sha256` in the committed `timeline.json`. Then ask the user to play the video on its page.

## Fix a Deploy That Failed on a Missing MP4

Until it's fixed, every push to `main` fails the same way, and the live site stays as it was. The failed run names each video and what's wrong. Staging uploads to a release of `cmu-sei/crucible`, and a re-run publishes a release and deploys the site, so ask the user before each. Run these from `demo-videos/pipeline/`.

**The timeline has an `mp4` checksum, but the library has no MP4 with it.** Only an MP4 with exactly that checksum fixes it. Any other build would publish a cut nobody merged. The fix commits nothing, so it doesn't need a branch, and the merged pull request already approved this cut.

1. Find the build whose MP4 has that checksum: run `sha256sum ../.data/splice/<id>/*.mp4 ../.data/published/<id>/*/*.mp4` (or under `$DEMO_VIDEOS_DATA`, if it's set), and any copies set aside.
2. If one matches, stage it with `--build <dir>`. Then `git status` must show no change in `docs/assets/videos/<id>/`; if it does, you staged the wrong build, so restore those files.
3. Re-run the most recent failed deploy run, not the one that first failed: re-running an older run publishes that older commit, and later commits stay off the site until the next push. Find it with `gh run list --repo cmu-sei/crucible --workflow deploy.yml --branch main --limit 1`, then run `gh run rerun <run-id> --repo cmu-sei/crucible --failed`.
4. If no build matches, stop and tell the user: nobody has the MP4 that `main` describes. The fix is a new pull request, either one that restores the video's previous files in `docs/assets/videos/<id>/` or one that publishes a rebuilt cut through the steps above. The user chooses.

**The timeline has no `mp4` (the video was never staged).** Staging writes a new `timeline.json`, so a re-run alone can't fix it, and the fix is a new commit. It reaches `main` the way every commit does:

1. Create a branch from the latest `main`: `git switch -c stage-<id>-video origin/main`.
2. Ask the user to confirm the build, then run `stage --dry-run` and `stage` as in [Stage, Commit, and Open the Pull Request](#stage-commit-and-open-the-pull-request).
3. Commit only `docs/assets/videos/<id>/`, push the branch, and open a draft pull request.
4. Tell the user it's ready for them. Their merge starts a new deploy, so nothing needs a re-run.

## Without Write Access

Follow "Without write access" in the publish steps of the README: run `stage --video <id> --no-upload`, which copies the files into the docs (poster included) without uploading, and commit them. Attach the build's MP4 to a pre-release in the contributor's fork (a draft there is invisible to maintainers), and link it in a draft pull request. The MP4 is public once attached, so ask the user before you create that release. A maintainer stages it with `--build`.

If the fork can't hold a release (releases turned off, or the user says no), open the draft pull request without the build, and ask in it for a maintainer to help. That is the whole fallback. Don't offer to commit the MP4, even to a throwaway branch, and don't offer a file-sharing service: both put a video nobody has reviewed somewhere the project doesn't control, and a commit keeps it in git history for good.

## Red Flags

| Thought | Instead |
| --- | --- |
| "Uploading to the public release is fastest" | There's no public upload path. The site changes only by merging, and the user merges. |
| "The user said ship it, so I'll mark the PR ready or merge it" | Open it as a draft, and tell the user it's ready for them. |
| "I'll push the fix straight to `main`" | Every change, even a one-line fix, goes through a draft pull request. |
| "The user is an admin and said to push to `main`" | Say the process is a draft pull request, and open one. They can merge it at once. |
| "I'll add `mp4` to the timeline by hand" | Only `stage` writes it, from the file it uploaded. |
| "I'll commit the MP4 to a temporary branch" | MP4s never enter git, on any branch or fork. |
| "In an emergency, a file host or a temporary commit works" | The fallback is a draft pull request asking a maintainer for help. |
| "A screenshot or a nicer frame makes a better thumbnail" | The poster is always the title card frame that `stage` takes. CI (`scripts/check_posters.py`) fails any other `poster.jpg`. |
| "The newest build is probably the one" | Match the checksum, or ask. |
| "A draft release on the fork keeps it private" | Maintainers can't see it. Use a pre-release, with the user's OK. |

## Related Skills

- [`recut-demo-video`](../recut-demo-video/SKILL.md): a new release's scenes, recorded and spliced into the published video.
- [`revoice-demo-video`](../revoice-demo-video/SKILL.md): new narration over the published picture.

Both end here.
