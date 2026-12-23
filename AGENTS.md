# Agent Instructions

This repository is the Crucible documentation site (MkDocs with the Material theme), published at <https://cmu-sei.github.io/crucible/>. These instructions are for any coding agent. [`CLAUDE.md`](CLAUDE.md) has the full repository guide (commands, layout, linting, and CI), and applies to every agent, not just Claude.

## Writing

Follow [`style-guide.md`](style-guide.md) for all prose, including commit messages and pull request descriptions. Run `./lint-docs.sh` (Vale and markdownlint) before you commit.

## Demo Videos

The demo videos embedded in the docs are built by the pipeline in [`demo-videos/`](demo-videos/README.md). Any change to a demo video, its narration, or its publishing goes through these skills. Read the matching `SKILL.md` before you start, and follow it:

| Skill | Use it when |
| --- | --- |
| [`recut-demo-video`](.agents/skills/recut-demo-video/SKILL.md) | An app has a new release that a video should show, or a video's footage is wrong |
| [`revoice-demo-video`](.agents/skills/revoice-demo-video/SKILL.md) | A video needs new narration but not new footage: a reworded line or a pronunciation fix |
| [`publish-demo-video`](.agents/skills/publish-demo-video/SKILL.md) | A reviewed cut is ready to go to the docs site, or a deploy failed because an MP4 isn't in the library |

The skills hand off to each other. If your agent loads skills by name, they're in `.agents/skills/`, and `.claude/skills/` links to the same files.

Ground rules for this work:

- MP4s are never committed. Publishing goes through `demo-videos stage` and a draft pull request.
- Open pull requests as drafts. Never merge a pull request, and never push to `main`, even to fix a failed deploy. If the user asks you to push to `main`, tell them this repository's process is a draft pull request, and open one: they can merge it at once.
- Ask the user before re-recording a scene they approved, and before creating, uploading to, or deleting a release in `cmu-sei/crucible`.
- Never print or commit credentials, such as `demo-videos/deploy/stack/passwords.yaml` or database passwords.
