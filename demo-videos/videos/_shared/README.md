# Shared Video Files

The files in `videos/_shared/` are shared by every video:

- `voices.yaml`: voice presets (`puck`: Kokoro `am_puck` at speed 1.25, prosody options, post chain).
- `pronunciations.yaml`: written-to-spoken rewrites for narration (captions keep the written text).
- `slides/`: HTML slide templates referenced by slide beats (`template: slides/title.html`),
  and `theme.css`, which all of them link.
- `slides/logos/`: the official Crucible and app logos (from `cmu-sei/crucible`
  `docs/assets/`; sources and license in `slides/logos/SOURCES.md`).
- `slides/sei/`: the SEI theme's assets the slides use: CMU and SEI marks (`assets/`,
  `TRADEMARKS.md`), Open Sans (`fonts/`, under the Open Font License (OFL)), and the theme's
  original stylesheet (`upstream/`). See `slides/sei/README.md`.
- `fonts/`: Inter (variable, `InterVariable.woff2`), under the OFL (`Inter-OFL.txt`); not used
  by the slides.

Changing anything here changes every video's content hash, so every video is rebuilt.

## Slides

The assembler (`pipeline/demo_videos/slides.py`) renders each slide beat in headless Chromium
at 1920x1080 and records it frame by frame at 30 fps: every CSS animation on the page is
paused and stepped to each frame's time, so slides have motion and the result is the same on
every build. Only the animated part is rendered (at most 6 s); the slide then holds its last
frame for as long as its narration (or `hold_min_s`, or 3 s for a silent slide) needs.
Slides of one scene are cross-faded (0.5 s); every scene fades in and out (0.8 s).

The page is served from this directory under a private origin, so relative URLs work
(`theme.css`, `sei/...`) and nothing is fetched from the network: a request the renderer
can't serve from this directory fails the slide.

Standard templates and their variables:

| Template | Variables |
| --- | --- |
| `slides/entry.html` | `app`: the Crucible entry slate, "`<app>`, part of the Crucible framework" (the first slide of every video) |
| `slides/title.html` | `app` (shown large), `logo` (a file in `slides/logos/`, shown beside the name), `tagline` |
| `slides/intro.html` | `heading`, `bullets` (up to 3; they appear one after another), `kicker` (optional label, default "Crucible") |
| `slides/apps.html` | `heading`, `kicker` (optional, default "Crucible"), `apps`: up to 3 of `{name, line, logo}` side by side (`logo` a file in `slides/logos/`; an app without one, such as Moodle, gets its name as a text tile). For narration about other apps, in place of holding on a page |
| `slides/outro.html` | `app` (optional, not shown): the Crucible outro, the last slide of every video: the Crucible logo (`logos/crucible-large.svg`) large on white with the built-in caption "Crucible Framework" below it (fixed, not a variable), no other text, no footer. `recap`, `docs_url`, and any other variable are ignored (validate warns) |
| `slides/closing.html` | deprecated: `text`, `links` (list of `{label, url}`); filled from `closing` in video.yaml, appended only when a video still has `closing` (no footer) |

Revision 3 ([video-authoring.md](../../docs/video-authoring.md), "Revision 3") says how a video
uses the entry slate, title card, and outro.

Every template also gets `footer` (video.yaml `footer`, shown as small print) and
`video_title`. A beat's `vars` override them.

**Template syntax** (a Mustache subset): `{{name}}` inserts a value, HTML-escaped; missing
values render as nothing. `{{#name}}...{{/name}}` repeats for each item of a list (inside,
`{{.}}` is the item and `{{key}}` reads a key of an item that is a mapping), renders once for
any other truthy value, and is skipped when the value is missing, false, or empty.
`{{^name}}...{{/name}}` renders only when `name` is missing, false, or empty.

**Theme:** the SEI reveal.js theme ported to stand-alone pages (`slides/sei/README.md`). The title card is the SEI title slide (gray field,
the red CMU/SEI panel over the tartan wave, the app name in Carnegie Red `#C41230`), the
intro slide is the SEI content slide (white, the grey logo box, red bullet markers), and
the closing card is the SEI closing slide (Carnegie Red, white text, gold links). Open
Sans throughout, Iron Gray `#6D6E71` for secondary text. Motion is limited to short fades,
rises, and slides. To add a template, link `theme.css`, use the `a-rise`, `a-slide`,
`a-fade`, and `a-grow` classes (with `animation-delay`) for motion, and use CSS animations
only: transitions are not stepped. Authoring rules: [video-authoring.md](../../docs/video-authoring.md), "Slides".
