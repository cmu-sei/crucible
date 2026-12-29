# Authoring an App Video

The pattern every app video follows, worked out on the Gallery video (`videos/gallery/`).
Paths here are relative to the `demo-videos/` directory. Read this guide with
[`pipeline/FORMATS.md`](../pipeline/FORMATS.md) (the file formats),
[`seed/README.md`](../seed/README.md) (the seed), the app's storyboard in
[`docs/storyboards/`](storyboards/README.md), the shared story in
[`docs/scenario.md`](scenario.md), and the narration style guide below, which is binding.
[`demo-videos/README.md`](../README.md) covers installing the pipeline, pointing it at a
Crucible stack, and rendering.

Before you write or recut a video, read [Lessons from Video Reviews](video-review-lessons.md):
the kinds of mistakes reviewers have found in earlier videos. Add new ones there.

## Narration Style Guide

The narrator is a colleague showing the app to another practitioner: plain, specific, and
unhurried. The tone is a technical demonstration, not marketing.

- **Say what is on screen, as it happens.** "The facilitator opens the Moves tab and advances
  to move two." Don't summarize what the viewer is about to see.
- **Use concrete nouns and verbs:** card, article, move, team, publishes, filters. Avoid
  "content", "experience", "functionality", and "solution".
- **Banned words and patterns** (`scripts/check_narration.py` checks them):
  - words: seamless(ly), powerful, robust, leverage, unlock, empower, streamline, elevate,
    cutting-edge, game-changer, delve, "dive in" or "dive into", journey, landscape, and
    effortless(ly);
  - openers: "In today's...", "Whether you're...";
  - closers: "That's it!" and "And that's not all";
  - phrasings: "not only X but also Y", and "It's not just X, it's Y";
  - lists: rhetorical triplets ("fast, flexible, and secure");
  - rhetorical questions: "Ever wondered...?" and "But what if...?";
  - filler: "simply", "just", "easily", "basically", "Now, let's..." and "Here we can
    see..." (at most once per video), and exclamation marks.
- **Write for the ear.**
  - Keep sentences to 8-22 words, and vary their length.
  - Use contractions, the way people talk.
  - Use at most one comma-heavy sentence per beat. Put the subject first, and avoid nested
    clauses.
  - Don't stack two acronyms in one sentence.
  - Spell out numbers the way they're spoken where it matters ("move two").
- **Don't repeat UI labels word for word** when the viewer can read them. Say why the person
  clicks.
- **Transitions are short and earned.** Instead of "Next, we'll take a look at the participant
  view", write "Here's what a Plant OT engineer sees."
- **One idea per beat.** A beat's narration should be about as long as its footage, and the
  pipeline fits footage to narration.
- **Pacing:**
  - at about 2.9 words a second, 3-5 minutes is roughly 450-800 words of narration;
  - intro slides take at most 25 seconds in total;
  - the first app screen appears within 35 seconds.

## Revision 3 (Binding: Wins Over the Rest of This Guide)

Review of the first finished videos changed every video. Where an older rule below
conflicts, this section wins.

### The Rules

1. **Never show a failure and explain it away.** No error, failed task, empty list that looks
   broken or console with no screen on camera, and no narration about what the stack lacks:
   no "we don't have a real hypervisor", "in a real exercise this would...", "the demo stack
   has no...", "the VMs are simulated here". If the stack can't show something working, leave
   it out (cut the beat, or end the scene before it). The video must feel like a real case.
2. **A general overview of the app's features.** Brightwater is only the sample data on
   screen. Narrate the feature in general terms ("the exercise network's VMs", "a
   workstation", "a team"), not Brightwater specifics (adding Human Machine Interface (HMI)
   screens, querying the historian, the plant's data logger). Name a sample object only when
   the viewer needs it to follow the screen. Exception: Gallery may stay specific to its
   scenario.
3. **"A fictional steel mill"**, never "made-up", anywhere (narration or slide text);
   **"player"**, never "learner".
4. **Pronunciations** (`videos/_shared/pronunciations.yaml`, checked with misaki in
   `pipeline/tests/test_pronunciations.py`): VM "vee em" as one smooth word (phonemes
   `/vˌiˈɛm/`, below), VMs "vee ems" (`/vˌiˈɛmz/`), HMI "H M I", HMIs "H M eyes", TopoMojo
   `[TopoMojo](/tˈOpOmˌOʤO/)` (`TOE-poh-moh-joh`, one word, not every syllable stressed), NPCs "N P Cees"; the
   Security Operations Center (SOC) stays "sock". Write the normal form in `text` (captions
   keep it); the table does the rest. Older respellings ("V Ms", "H M Is", and "N P Cs")
   came out as letters plus "S" or "is".
5. **Slides:** every video opens with the **Crucible entry slate**, then the **title card**
   with the app's logo beside the Crucible logo, and ends with
   the **Crucible outro** (a large stand-alone Crucible logo on white with the fixed caption
   "Crucible Framework" below it, no other text; its narration points to the
   documentation). The old closing card is deprecated. Keep intro slides short: the video is
   not a slide deck. The title card is also the video's **poster**, the thumbnail the docs
   page shows before it plays: a video has exactly one title card, and the poster is the
   frame in its middle (for the platform video, the middle of its Crucible slate,
   `slides/platform-entry.html`). `demo-videos stage` takes that frame from the MP4, and CI
   fails a pull request whose committed poster isn't it ("What the Checks Do", below).
6. **Define the app's own terms** the first time they appear, in a few words.

### The Three Slides

Logos are in `videos/_shared/slides/logos/` (official marks from `cmu-sei/crucible`
`docs/assets/`, with sources and license in `SOURCES.md`). The theme is described in
`videos/_shared/slides/sei/README.md`.

| Template | Variables | What it shows |
| --- | --- | --- |
| `slides/entry.html` | `app` | the Crucible logo and wordmark, and "**`<app>`**, part of the Crucible framework"; the SEI logo box and footer. The same for every video except `app` |
| `slides/title.html` | `app`, `logo`, `tagline` | the SEI title slide: the Crucible logo in the kicker, the app's logo (`logos/<logo>`) beside the app name, the tagline below |
| `slides/outro.html` | `app` (optional, not shown) | a white full frame with one centered lockup: the Crucible logo large (640 pixels) and just below it the caption **"Crucible Framework"** (Open Sans 64 pixels, "Crucible" bold black, "Framework" light iron gray). Nothing else: no recap, no URL, no SEI footer or unit mark. The caption is a fixed part of the template, the same in every video, not a variable. The logo fades and scales in over 0.6 s, from 0.4 s (once the scene's 0.8 s fade-in from black has brought the white up) to 1.0 s; the caption fades and rises in a beat later, from 0.75 s to 1.25 s; then both hold. `recap`, `docs_url`, `caption`, and any other variable are ignored (the slide is the same) and `demo-videos validate` warns about them (rule `outro-text`, an error under `--strict`) |

**An app that works alongside Crucible** rather than being part of it (GraySpace) opens with
`slides/entry-alongside.html` instead (`app`): the same slate, with the line "**`<app>`**
works alongside the Crucible framework". It counts as the entry slate (rule `entry-slate`).

**Scoped shared files.** Every file in `videos/_shared/` is in every video's content hash, so
adding one would rebuild all the videos. A file added for one video (or a few) goes into
`render.SCOPED_SHARED` instead: only the videos whose slide beats use it (as `template`, or as
`vars.logo` under `slides/logos/`) hash it. `slides/entry-alongside.html` and
`slides/logos/grayspace.svg` are scoped; a scoped logo names its source in its own comment,
since `SOURCES.md` is hashed by every video. Don't move an existing file there: that changes
the hash of every video that doesn't use it.

`logo` is the filename in `slides/logos/`: `player.svg`, `caster.svg`, `alloy.svg`,
`steamfitter.svg`, `cite.png`, `gallery.png`, `blueprint.png`, `topomojo.svg`,
`gameboard.svg`, `ghosts.png`, `grayspace.svg`. Limits: `app` is the app's name only (12
characters fit beside the logo; Steamfitter is the longest); `tagline` is one line (about 45
characters; Steamfitter's example wraps at 58). The outro takes no text: its caption is
built in.

The outro's logo is `logos/crucible-large.svg`, an all-vector build of the official
`crucible.svg` (whose rainbow "C" is a small embedded bitmap that blurs when large), made by
`pipeline/bin/crucible-logo-large.py`; `logos/SOURCES.md` says how.

How a video uses them: the first scene is a slide scene with the entry slate and the title
card as two beats (they cross-fade); the last scene is a slide scene with the outro; there is
no `closing:` key.

```yaml
scenes:
  - id: title
    title: Title
    kind: slide
    budget_s: 14
    beats:
      - id: entry
        template: slides/entry.html
        vars: {app: Steamfitter}
        text: Steamfitter is part of Crucible, a framework for cyber exercises.   # or silent
        hold_min_s: 2.5
      - id: card
        template: slides/title.html
        vars: {app: Steamfitter, logo: steamfitter.svg, tagline: Scripted tasks for the exercise network}
        text: >-
          Steamfitter runs tasks on an exercise's VMs on a schedule, so an exercise unfolds
          the same way every time.
  # ... app scenes ...
  - id: outro
    title: Learn more
    kind: slide
    budget_s: 14
    beats:
      - id: outro
        template: slides/outro.html
        vars: {app: Steamfitter}   # no recap: the outro is the logo and its built-in caption (rule `outro-text`)
        text: >-
          To learn more about Steamfitter and the other Crucible apps, see the Crucible
          documentation.
        hold_min_s: 5
```

- **Entry slate:** silent (`hold_min_s: 2.5`) or one sentence of at most about 12 words. Don't
  read the slate's line aloud word for word.
- **Title card:** one or two sentences on what the app is for. Entry and title together stay
  under about 15 s.
- **Outro:** one short spoken line pointing to the Crucible documentation (the call to
  action is spoken, not written on the slide); say "the Crucible documentation", don't spell
  the URL. The logo is in place by 1.0 s and its caption by 1.25 s; hold it about 3-5 s
  (`hold_min_s`), so the line ends on the logo rather than a cut.
- **Old videos** (still with `closing:` and no entry slate) keep working: the assembler
  appends the old closing card only when `closing:` is there. `demo-videos validate` warns
  about them.

### What the Checks Do

`demo-videos validate` enforces the rules (`pipeline/demo_videos/rules.py`, run by
`scripts/test.sh`). Every finding starts with its rule ID and names the beat, for example
`videos/caster/video.yaml: scenes[2] (project).beats[4] (mock): error: [stack-caveat] beat
project/mock: narration says 'This demo' ...`. A video counts as **converted** once it uses
`slides/entry.html` or `slides/outro.html` (or has no `closing:`).

| Rule ID | Checks | Converted video | Not yet converted |
| --- | --- | --- | --- |
| `made-up` | "made-up" or "made up" in narration, slide `vars`, or `closing` text ("made up of" is fine) | error | error |
| `learner` | "learner", "learners", "learner's" (rule 3: say "player") | error | error |
| `fictional-example` | the example described as anything but "a fictional steel mill": "an imaginary, invented, fake, pretend, hypothetical, sample, or demo steel mill, company, or plant", "a fictional company" | error | error |
| `stack-caveat` | caveats about what the stack lacks (rule 1), in narration and slide text: "no (real) hypervisor", "in or on a real exercise, case, range, deployment, or network", "in real VMs", "this demo", "demo stack", "this stack", "the stack has, can't, or lacks ...", "mock(ed)" (not "mock exercise" or "mockup"), `vMock`, simulated *machines* ("simulated VMs or consoles", "they're simulated", "simulates one"; not "simulated users"), "no real VMs or machines", "the stack or demo has no VMs", "we don't have" (not "we don't have to"), "isn't deployed, installed, or connected", "would work", "can't run, work, or show ... here", "can't run the push, launch, or apply" | error | warning |
| `entry-slate` | the first beat of the video is `slides/entry.html` | error | warning |
| `title-card` | a `slides/title.html` beat, with `vars.logo` | error | warning |
| `outro` | the last beat of the video is `slides/outro.html` | error | warning |
| `outro-text` | the outro has no per-video text: no `recap`, no `docs_url`, no `caption` of its own, no other variable except `app` (the pointer to the documentation is spoken). The only text on the slide is the template's built-in caption "Crucible Framework" (`rules.OUTRO_CAPTION`), which needs no variable; `caption: Crucible Framework` is tolerated as a no-op. The template ignores the rest, so the video still renders the logo and the fixed caption | warning (error under `--strict`) | not applicable: an outro makes a video converted |
| `closing-card` | no deprecated `closing:` key | error | warning |
| `runtime` | only with `max_runtime_s` (the platform video): the estimated runtime (the budget check's estimate, all scenes) is at most `max_runtime_s`; a `budget_total_s` over it is always an error | warning (error under `--strict`) | warning (error under `--strict`) |
| `seed-order` | the `seed:` list names an app after the apps it links to (`SEED_AFTER` in `pipeline/demo_videos/seeding.py`: Alloy after Player, Caster, and Steamfitter; Gameboard after TopoMojo; Blueprint after Player, Gallery, and CITE); only pairs where both are listed | warning (error under `--strict`) | warning (error under `--strict`) |

The platform video's `slides/platform-entry.html` counts as both the entry slate and the
title card (see "Platform Video", section 10).

Two more checks hold the poster to rule 5. `demo-videos validate` fails any video, converted
or not, that hasn't exactly one title card: one `slides/title.html` beat, or in the platform
video one `slides/platform-entry.html` beat. `scripts/check_posters.py`, run by
`scripts/test.sh` and by the docs site's Lint and Build Docs workflow on every pull request,
fails when a committed `docs/assets/videos/<id>/timeline.json` has no `poster` record, or the
record names another beat than the video's title card, or another time than its middle, or
an image other than the committed `poster.jpg`. Never edit the poster or its record by hand:
`demo-videos stage` writes both (`--no-upload` writes them without uploading the MP4).

**`demo-videos validate --strict`** (final-check mode) makes every warning of these rules an
error. Run it on every video before you call it finished: `demo-videos validate --strict
videos/<app>`. Other warnings (a non-literal `demo.beat` ID, a long title name, an unused
`allow`) stay warnings; `--werror` makes those errors too.

Validate also **errors** on a `logo` that isn't a file in `slides/logos/` and an entry
slate without `app`, and **warns** when the title card's `app` is longer than 12 characters.
`scripts/check_narration.py` checks the style guide's banned words (narration only).

The caveat list was tuned against every video in the repository: it flags the caveat beats
that the Revision 3 rewrite removed and nothing in the current videos. Ordinary lines it
leaves alone include "simulated people doing their jobs" (GHOSTS), "Incident Command has no
machines to look after", "a placeholder name until ...", and "the team is made up of ...".

**Opt-out, per beat**, for a genuine false positive of a text rule (`made-up`, `learner`,
`fictional-example`, `stack-caveat`). The reason is required, and the reviewer reads it:

```yaml
      - id: timeline
        text: A timeline can say the machines are simulated as idle overnight ...
        allow:
          - rule: stack-caveat
            reason: GHOSTS's own feature (simulated activity), not a caveat about the stack
```

An `allow` that suppresses nothing is a warning; an unknown rule ID or a missing reason is an
error. Structure rules have no opt-out.

### Moving a Video to Revision 3

1. Replace the title scene with the entry slate and title card (with `logo`), add the outro
   scene (no `recap`), and delete `closing:`. From then on every rule above is an error.
2. Rewrite the narration under rules 1, 2, 3, and 6.
3. Cut every beat that shows a failure, or end the scene before it.
4. Check that `demo-videos validate --strict videos/<app>` and `scripts/check_narration.py`
   pass.
5. Render, and check section 7 of the [QA checklist](video-qa-checklist.md).

## 1. File Layout

```text
videos/<app>/
  video.yaml          # the manifest: scenes, beats, narration, slides, seed: [...]
  scenes/<scene>.py   # one script per app scene: setup(demo, vars) and run(demo, vars)
  edits/<scene>.json  # optional hand-written cuts and holds (FORMATS.md section 5)
seed/<app>.py         # the app's Brightwater seed and its scene helpers (seed/README.md)
```

The structure of `video.yaml` is the same for every video:

1. `title`: the Crucible entry slate (`slides/entry.html`) and the title card
   (`slides/title.html`: `app`, `logo`, `tagline`), with a sentence or two of narration
   (Revision 3).
2. `intro`: one or two slide beats, `slides/intro.html` (`kicker`, `heading`, up to 3
   `bullets`): what the app is for, then its core concepts. Together they take at most 25 s,
   and the first app screen must appear within 35 s (Gallery: 0:29.5).
3. One `app` scene per storyboard step, each a chapter. Split a step when it needs a
   different user (each scene has one `login`) or when it changes state another scene
   depends on.
4. `outro`: the Crucible outro (`slides/outro.html`: the Crucible logo on white with its
   built-in "Crucible Framework" caption, no other text; `app` only), the last scene
   (Revision 3), narrated with one line pointing to the Crucible documentation. The old
   closing card, `closing:` (silent: `text` and `links`, not a scene), is deprecated.

**Standing on its own.** Each app video must make sense to a viewer who has seen none of
the others ([QA checklist](video-qa-checklist.md), section 4). Introduce the example data
once, in one short line of narration, the first time it's named (Gallery,
`collection/open`: "The example is a ransomware exercise at Brightwater Steel Works, a
fictional steel mill"). Explain the app's terms the first time they're said (Gallery's
intro: collection, exhibit, moves, and injects). Mention other Crucible apps only in passing,
with a few words saying what each is.

**Don't say on slides that the scenario is fictional.** No "Brightwater Steel Works is a
fictional company" in slide `vars`, `footer:`, or the outro. The one line in the narration
is enough.

**Pronunciations.** Write narration the way it should read in the captions, and let
`videos/_shared/pronunciations.yaml` change it for the voice. The table is matched
case-sensitively on whole words, and only the text-to-speech input changes (captions and
transcripts keep the written form). Rules from the Gallery video:

- **"SOC" is spoken "sock":** write "SOC" and "SOC's", never "S O C", "S.O.C.", or the plural
  `SOCs` (a unit test in `pipeline/tests/test_text.py` checks every video).
- Other acronyms are spelled out letter by letter (`HMI: H M I`) or said as a word
  (`CITE: sight`, `MSEL: measle`). Add a plural or possessive form as its own entry.
- Add a respelling only after you've heard the voice get it wrong, and check the `spoken`
  text in the narration cache (`$DEMO_VIDEOS_CACHE/tts/**/marks.json`, by default under
  `~/.cache/demo-videos/tts/`).
- **A spelled-out acronym that must sound like one word gets phonemes, not a respelling.**
  Each word of a respelling gets its own primary stress, and the space between words is a
  token with its own duration. So the respelling `vee em` came out as `vˈi ˈɛm`: `vee`, a
  beat, then `EM`, which a reviewer heard as two words. The table gives misaki inline
  phonemes instead: `VM: "[VM](/vˌiˈɛm/)"`, and `VMs` or `VM's` as `/vˌiˈɛmz/`. That is how
  the voice says "TV" (`tˌivˈi`): a weak first syllable and the stress on the second.
  Measured with the pipeline's Kokoro worker (`am_puck`, 1.25x, the render's prosody
  options) on "Each team gets its own VMs.", "Open the VM console.", and "The VM list shows
  every VM.": `vee` to `em` took 125-150 ms of predicted duration (vowel peak to peak
  155-185 ms), and the phonemes take 75-100 ms (100-150 ms). There's no dip below -10 dB in
  either form, so the old "gap" was timing and stress, not silence. The three sentences take
  5.9 s, against 6.5 s before. The respelling `veeem` came out `vˈiəm` (wrong vowel), and
  `vee-em` phonemizes to the same phonemes as the phonetic form. Check new phoneme entries
  with the misaki test in `pipeline/tests/test_pronunciations.py`.

Scene IDs are kebab-case. Script files use underscores (`scenes/new_article.py` for
`new-article`). `start_url` is a path on the app (`/admin`,
`/?exhibit=<fixed seed id>&section=wall`): use the fixed IDs from `seed/ids.py`, never IDs
looked up at runtime. Add `seed: [<app>, ...]` for every app whose data the video shows
(Gallery: `[gallery, player]`).

**Budgets.** `budget_s` per scene must cover the estimated narration (2.9 words/s) plus
holds plus 2.2 s of fades, and `budget_total_s` must cover their sum; `demo-videos
validate` checks both. They are checks, not targets: the real length comes from the
narration, and from the footage, which the pipeline speeds up to at most 2x (8x with
`timelapse: true`) or pads with stills.

**Runtime.** Aim at 450-800 words of narration for 3-5 minutes. The Gallery draft's first
render had 400 words and ran 2:26. Adding scenes with real content (writing an article,
card teams, an observer switching teams) brought it to 517 words and 3:14. Don't pad the
narration instead: the style guide forbids it, and it shows as frozen footage.

## 2. Scene Scripts

```python
"""<video> / <scene>: what happens, and what state it changes (and how setup resets it)."""

from demo_videos import seeding        # only if setup() resets state

def card(page, name):                  # small locator helpers at the top of the file
    return page.locator("mat-card").filter(has=page.get_by_role("heading", name=name, exact=True))

def setup(demo, vars):                 # off camera: after sign-in and the start_url load
    ...

def run(demo, vars):                   # on camera
    page = demo.page
    demo.beat("wall")                  # every beat of the scene, once, in manifest order
    demo.hover(card(page, "Intel").get_by_text("2 unread"), dwell_s=0.6)
    demo.beat("open")
    demo.click(card(page, "Plant Reports").get_by_role("button", name="Details"))
    ...
```

- **Locators:** prefer `get_by_role(..., name=..., exact=True)` and `get_by_text(...,
  exact=True)`, scoped to a container (a card, a dialog, an expansion panel). Every
  pointer target must resolve to exactly one visible element, so ambiguity fails the take.
  Watch for labels that occur twice, such as a filter called "Move" and a column called
  "Move".
- **Native tooltips are removed:** the recorder moves every `title` attribute to
  `data-wt-title` (`recorder.NO_TOOLTIPS_JS`), so select icon-only buttons with
  `page.locator('button[data-wt-title="Wall"]')`, never `[title=...]`. A title also no
  longer names a button for `get_by_role`.
- **Changes:** mark anything that saves data `submits=True` (Save, Advance, Mark as read), so
  dry runs skip it. In a dry run the state after it doesn't exist, so guard waits on the
  result with `if not demo.dry_run:`.
- **Moving with purpose:** one hover per thing the narration names, with a short dwell
  (0.3-0.8 s). Put a final pause on a result inside `with demo.keep():`, or the freeze cut
  removes it. A beat whose footage is much shorter than its narration ends on a frozen
  still. `timings.md` shows this as "Held" (aim under 3 s); add a hover on the next thing
  the narration mentions, rather than a `pause`.
- **Park the cursor off what's being read.** A hover lands on the middle of its target, so
  a long final dwell on a headline or a badge leaves the pointer (or the I-beam) over the
  words the viewer is reading. Hover the text briefly (0.5-0.6 s), then rest on something
  next to it: the row's edit button, the card's View button, a nearby field. The Gallery
  scenes end their long dwells this way.
- **Typing** runs at 12-18 characters/s, and a beat's footage plays at 2x at most. Keep
  typed text short: the Gallery article body was cut from 77 to 49 characters to fit its
  beat.

## 3. Setup and Reset (Repeatable Takes)

Any scene can be re-recorded alone, in any order, so each `setup()` must create the state
its scene starts from. Don't rely on the scene before it. A full render starts with
`demo-videos seed --reset --app <seed apps>`, and scene setups reset only what they need:

| The scene... | `setup()` does | Gallery example |
| --- | --- | --- |
| reads only | nothing, or picks off-camera filters | `collection.py` |
| shows state that another scene changes | puts that state back | `teams.py`: `gallery.set_move(s)` (an earlier take of `news` left move 2) |
| changes seeded state | restores it before the take | `advance.py`: `set_move(s)` back to move 1, inject 1 |
| creates something | deletes the leftover by its (unseeded) name | `new_article.py`: `gallery.delete_article(s, NAME)` |
| depends on read marks or other per-user state | a full reset | `participant.py`, `news.py`: `seeding.reset(vars["stack"], "gallery")` |

```python
def setup(demo, vars):
    gallery = seeding.module("gallery")
    s = seeding.app(vars["stack"], "gallery", log=lambda m: None)   # AppSeed, as admin
    gallery.set_move(s)                                 # or delete_article(s, NAME), ...
    demo.page.reload(wait_until="load")                 # the page loaded before setup ran
    demo.wait(demo.page.get_by_text("Move 1, Inject 1"), timeout_s=30)
```

- After changing data through the API, **reload** the page, and **wait for the state the
  first beat shows** (waits in setup have no 3 s limit).
- Off-camera UI preparation (opening a panel, picking a filter) goes in `setup()` with
  plain Playwright calls (`page.get_by_role(...).click()`).
- Objects created on camera use names that **aren't in the seed**, so the next full seed
  run also deletes them.
- Some state can't be reset per scene. In Gallery, an observer's unread counts combine the
  team members' read marks, so `advance/observe` depends on what `participant` read. Write
  narration that is true either way (no number), and note it in the script's docstring.
- If the video needs seed changes, make them in `seed/<app>.py`, with a test. Gallery's
  draft made the facilitator an exhibit observer on Incident Command and turned on the
  exhibit's Advance button, so the move could be advanced on camera.

## 4. Sign-In and Hidden Spans

- `login: <user>` signs the user in off camera through Keycloak (`demo_videos.login`)
  before `setup()`. Never film a sign-in. For a second user, add a second scene.
- **GraySpace** (`app: grayspace`) has its own local accounts, not Keycloak: never give its
  scenes `login:`. Sign in off camera in `setup()` with the seed's helper, which fills
  GraySpace's `/signin` form as a seed user (`admin` or `builder`, with the seed password
  from the environment, see `seed/README.md`) and opens a page. GraySpace keeps the session
  in the tab's `sessionStorage`, so the scene's own page has to sign in:

  ```python
  from demo_videos import seeding

  def setup(demo, vars):
      gs = seeding.module("grayspace")
      gs.reset_core(seeding.app(vars["stack"], "grayspace"))   # no link or router left down
      gs.sign_in(demo.page, vars["stack"], "builder", path="/d/net1/map")
  ```

  The seed's starting state (deployment `net1` with the Brightwater enclave running, the
  empty `bwr` for the wizard) is in `seed/README.md`, "GraySpace". A GraySpace video lists
  `seed: [grayspace]`.
- `with demo.hidden():` drops footage from the cut. Use it for waits the viewer shouldn't
  sit through: a page that reloads its data after navigation, a list that loads after a row
  opens. A wait outside `hidden()` that takes longer than 3 s fails the take, by design.

  ```python
  demo.click(page.locator('button[data-wt-title="Wall"]'))
  with demo.hidden():  # the wall reloads its cards
      demo.wait(card(page, "Plant Reports").get_by_role("button", name="Details"))
  ```

## 5. Recording and Iterating

Record from a machine where the stack's hostnames resolve and the recorder's runtime is
installed (Xvfb, openbox, xdotool, ffmpeg, and Playwright's Chromium:
[`demo-videos/README.md`](../README.md)). Point the pipeline at your stack config and the
seed users' passwords ([`deploy/README.md`](../deploy/README.md)):

```bash
export DEMO_VIDEOS_STACK_CONFIG=$PWD/deploy/stack/stack.yaml   # your copy of stack.example.yaml
export DEMO_VIDEOS_PASSWORD_ADMIN=...                          # one variable per seed user
cd pipeline
# iterate on one scene: a dry run (no capture, no submits), then a real take
uv run --extra record demo-videos record --video <app> --scene <scene> --dry-run
uv run --extra record demo-videos record --video <app> --scene <scene>
# the full build: seed --reset, record, narrate, assemble -> .data/published/<app>/latest/
uv run --extra record demo-videos render --video <app>
# after an edit: re-record only what changed, re-voice changed lines, reassemble
uv run --extra record demo-videos recut <app> --plan   # what it would record, and why
uv run --extra record demo-videos recut <app>          # -> .data/out/<app>/
```

For GraySpace scenes, merge a GraySpace stack config fragment into your stack config, and
point `DEMO_VIDEOS_STACK_CONFIG` at the result:

```bash
uv run demo-videos stack-merge --out /tmp/stack.yaml ../deploy/stack/stack.yaml <grayspace-fragment.yaml>
export DEMO_VIDEOS_STACK_CONFIG=/tmp/stack.yaml
```

### Inline Edits: `demo-videos recut`

Every take is addressed by its scene's **footage fingerprint** (`pipeline/FORMATS.md`,
section 11): a hash of what can change the footage, the scene's script and its `_*` helpers,
its `video.yaml` entry without the narration, the video's seeds, the recorder code, and the
`after:` calls of earlier scenes. Narration text, pronunciations, voices, slides, and
timings (`hold_min_s`, `timelapse`, `title`, `budget_s`) are not in it. `demo-videos recut
<video>`:

1. prints, per app scene, `reuse take <id>` or `record`, with the inputs that changed;
2. if a scene records, runs `seed --reset` for the video's `seed:` apps (`--no-seed` skips
   it), then `record --scene` for just those scenes;
3. assembles with every scene's take; narration is cached per line, so only changed lines are
   synthesized, and the per-scene assembly cache skips unchanged scenes.

| You changed | `recut` records |
| --- | --- |
| a beat's `text`, a pronunciation, a slide, `hold_min_s` | nothing |
| one scene's script, `expect`, beat IDs, `before:` | that scene |
| an `after:` call | that scene and the app scenes after it |
| a `_*` helper in `scenes/`, the video's seed, the recorder | every scene that depends on it |

Your Crucible deployment itself isn't in the fingerprint: after you upgrade an app or
change its settings, re-record its scenes with `--scene <id>` or `--all`.

`--scene <id>` (repeatable) records that scene even if its take is current (a flaky take),
`--all` records every scene, `--plan` stops after printing the plan, and `demo-videos takes
--video <app> [--inputs]` shows the fingerprints and their inputs. `demo-videos render`
makes the same decision (`render --rerecord` forces a full re-record), so a narration-only
change re-voices and reassembles without recording.

A failed take keeps its directory (`.takes/<app>/<scene>/<take>/`): `events.jsonl` shows the
last action, and the end of `clip.mkv` shows why it failed:
`ffmpeg -sseof -1 -i clip.mkv -frames:v 1 last.jpg`. To explore a page before scripting it,
run a short Playwright script with `Display`, `Browser`, and `keycloak_login` from the
pipeline, and take screenshots and `inner_text("body")`. Reading the app's UI source, at the
version your stack runs, answers what the page alone can't, such as which role sees a
button.

## 6. Self-Review: Frames, Timings, Transcript

```bash
cd pipeline
uv run python bin/review-material.py /tmp/review ../.data/published/<app>/latest/crucible-<app>.mp4 \
  --video-yaml ../videos/<app>/video.yaml
```

This writes `timings.md` (per beat: start, duration, narration, footage speed, held time,
plus the timeline's warnings), `transcript.md` (beat IDs, times, narration, and slide text),
`frames/` (one every 5 s and one at each beat start), and `picks/` (12 representative
frames, 1280 pixels wide). Look at every frame: tile them nine to an image with ffmpeg
`xstack` to save time. Read the transcript aloud in your head. Then check:

- each beat's picture matches its narration at that moment;
- no sign-in screens, spinners, error banners, half-loaded lists, or browser UI (bubbles,
  tooltips, spell-check squiggles);
- no beat at the 2x cap ("clamped" warning), no held time over about 3 s;
- the first app frame within 35 s, and the total within 3:00-5:00.

Share the review material with reviewers. Keep it out of the repository.
To publish a finished video to the Crucible docs site, see
[`demo-videos/README.md`](../README.md), "Publish a Video to the Docs Site".

## 7. Camera CSS and the Browser Scale

**The settings that avoid truncation**, in short (all pipeline defaults; don't override
them per video):

| Setting | Value | Where |
| --- | --- | --- |
| Window | `--kiosk --window-size=1920,1080` (no address bar or tabs on camera) | `demo_videos.browser` |
| Device scale | 1.25 (`SCALE`), so the CSS viewport is 1536x864 | `demo_videos.browser`, `recorder.SCREEN` |
| Capture | 1920x1080 at 30 fps | `recorder.SCREEN` |
| Profile | no password manager, no spell check, no native tooltips (`NO_TOOLTIPS_JS`) | `demo_videos.browser`, `demo_videos.recorder` |
| App bugs that clip text | camera CSS, below | `videos/_shared/app-css/<app>.css` |

The recorder's Chromium runs in kiosk mode at 1920x1080 with device scale 1.25, so the CSS
viewport is 1536x864 (`window.innerWidth/innerHeight`, checked in the QA). Keep that
default. The Gallery QA compared scales 1.25, 1.1, and 1.0 and a 1440x900 laptop at scale 1.
Every clipped label in Gallery was clipped the same way at all four settings, so the cause
was the app's fixed-size controls, not the recorder's scale. Scale 1.25 keeps text the most
legible at 1080p.

When an app's own layout clips text on camera, work around it with **camera CSS**:
`videos/_shared/app-css/<app>.css`. The recorder adds it to every page of that app's
takes (`recorder.app_css`), and it's part of every video's content hash. Rules:

- only to undo clipping or overflow bugs (a fixed-width select, a panel that takes its
  trigger's width), never to restyle;
- a comment starting with `Upstream:` above every rule says which app bug it works around
  (a unit test checks this), and the video's QA notes list it as an upstream issue;
- prefer avoiding the control on camera if that reads as naturally.

Gallery's file widens the team selector's option panel ("SOC" was cut to "SO") and the
admin "Select a Collection" field (`Brightwater Steel Works ranso...`).

## 8. Pitfalls We Hit (Gallery)

- **One recording at a time.** Scenes reset the seed and advance the exhibit, so two
  recorders against the same stack at once break each other's takes. Narrating and
  assembling are safe to run alongside.
- **Containers evicted mid-render.** If you record in Kubernetes, a cluster autoscaler can
  consolidate an underused node and evict the pod, and the render is lost. Run the recorder
  as a Job or a pod that the autoscaler won't disrupt, and check the stack's pods before
  you debug a scene that failed on a connection error.
- **"Save password?" bubble.** Chromium offered to save the Keycloak password after
  sign-in. The bubble sat over the top right of the page on camera and swallowed the next
  click there, while the in-page hit test saw nothing wrong. Fixed in
  `demo_videos.browser` (profile preferences turn off the password manager).
- **Native tooltips.** A dwell of about half a second on a titled element (most Crucible
  headings, badges, and buttons) popped up a black tooltip on camera. Fixed by
  `recorder.NO_TOOLTIPS_JS`: select by `data-wt-title`. A first version that removed titles
  only during hover broke locators when Angular re-rendered rows under the cursor.
- **Spell-check squiggles** under typed names (`LockHarbor`). Off in the profile now.
- **CPU limit and duplicated frames.** With a container CPU limit of 2, Chromium was
  throttled while it rendered the busy admin pages, ffmpeg duplicated one frame at capture
  start, and the capture check failed the take. Removing the CPU limit (and requesting 1
  CPU) fixed it. Settling the page in `setup()` (`wait_for_load_state("networkidle")` plus
  1.5 s) didn't help on its own.
- **Playwright's "not enabled".** Buttons inside a `disabled` Material expansion-panel
  header (Gallery's article rows) count as disabled for Playwright's `click()`, but the
  recorder's real pointer click works. Don't explore with `locator.click()` and conclude
  that the button is dead.
- **Scrolling inside dialogs.** `demo.scroll(to=field)` stops at once when the field is
  already inside the viewport but hidden behind the dialog's edge. The hit test then
  reports "covered by `cdk-overlay-backdrop`" or "by `mat-dialog-actions`". Scroll the
  dialog by distance instead: `demo.scroll(dialog.get_by_text("Description (required)"),
  by=350)`.
- **Filters that stick.** Gallery's archive keeps the last card filter (opening a card's
  Details sets it), so a later search found nothing. Reset the filter on camera, as the
  user would.
- **State left by other scenes.** The teams scene showed "move 2" because a take of a later
  scene had advanced the exhibit. Reset what a scene shows, not only what it changes.
- **Waits that match too early.** "OT" matched in both the Exhibit Teams list and the
  Article Teams list, so the wait passed before the right-hand list had loaded, and the
  frame showed "No results found". Scope waits to the container that must change.
- **Short footage, long narration.** The opening beats held a still for 4-5 s. Add the
  hovers the narration implies.

## 9. Slides

Every slide uses the SEI theme (`videos/_shared/slides/sei/README.md`). The templates are
the only ones: `slides/entry.html` (`app`), `slides/title.html` (`app`, `logo`, `tagline`),
`slides/intro.html` (`kicker`, `heading`, `bullets`), and `slides/outro.html` (`app`; the
logo and the built-in "Crucible Framework" caption); see "Revision 3" above for the entry
slate, the title card's logo, and the outro. `slides/closing.html` (filled from `closing:`)
is deprecated: only videos not yet moved to Revision 3 still use it. Rules:

- **No "fictional company" notes** on any slide, footer, or closing card, and leave out
  `footer:` in `video.yaml` unless your reviewers ask for a line. Brightwater is introduced
  in one line of narration instead.
- **Fit, don't shrink.** These are the limits at the theme's sizes:
  - `app`: one word or two (the title is 128 pixels; about 20 characters fit on a line);
  - `tagline`: one line, at most about 50 characters;
  - `heading`: one line, at most about 40 characters (the column stops short of the
    corner logo);
  - `bullets`: up to 3, each one line of at most about 55 characters, written as a phrase
    and not a sentence;
  - `kicker`: the app name (the default is "Crucible");
  - `closing.text`: at most 3 lines, about 120 characters, and no lead-in such as "Shown:"
    (Gallery's first version had 150 characters and wrapped to four lines, the last one a
    single word);
  - `footer`: one short line, if used.

  A slide that runs over gets cut, not reflowed. Check the frame.
- **Motion is fixed by the templates.** The title fades and rises in about 1.4 s. Intro
  bullets slide in one after another at 0.7, 1.3, and 1.9 s, so the narration should reach
  the first bullet after about a second. Don't add your own animation: there are no custom
  templates per video, no transitions (the renderer steps only CSS animations), and nothing
  flashy.
- **Brand:** only the palette in `theme.css` (Carnegie Red accent, Iron Gray secondary
  text). The CMU and SEI marks stay where the templates put them; don't recolor, crop, or
  move them, and don't add other logos than the Crucible and app marks in `slides/logos/`,
  which the templates place.
- **Offline:** a template may only reference files under `videos/_shared/`. The renderer
  fails a slide whose request it can't serve, and `scripts/test.sh` checks the references.
- **Check:** extract a frame at the end of each slide beat (section 6) and look for
  wrapping, overflow into the footer, or text under the logo box.

## 10. Platform Video

`videos/platform` tells one exercise across every app, re-recording scenes with the app
videos' own scene scripts. These options exist for it. Any video may use them; the app
videos use only `REUSES`, for scene files of their own video:

- **Another video's scene script:** `script: ../<video>/scenes/<file>.py`. It must be in
  another video's `scenes/` directory (never `_shared/` or outside `videos/`);
  validate checks its beats against the file as usual. A script of this video that loads
  another video's helper declares it at module level, read statically:
  `REUSES = ["player/scenes/facilitator.py"]` (paths relative to `videos/`). The content
  hash then includes every file of each reused video's `scenes/` (labeled
  `reused/<video>/scenes/<file>`), so a change to the app's script re-renders this video.
  A scene file of the same video that a script loads, other than a `_*` helper, goes in
  `REUSES` too (`REUSES = ["gameboard/scenes/scoreboard.py"]` in the Gameboard video's
  `game.py`): the footage fingerprint covers the `_*` files next to a script, and the
  scripts `REUSES` names, nothing else. A test
  (`test_every_scene_declares_the_scene_files_it_loads_in_reuses`) fails on a load that
  `REUSES` doesn't name.
- **Cut beats:** `cut: true` on a beat of a reused script leaves it out of this video. A cut
  beat has only `id` and `cut` (no `text`, `hold_min_s`, `template`, `vars`). Its actions
  still run, off camera: its footage up to the next beat is a hidden span. A run of cut beats
  at the end of the scene ends the take at the first one's `demo.beat()`, so the script's
  later actions (saves, read marks) never run. Narration, captions, transcript, and budgets
  skip cut beats; a scene keeps at least one beat.
- **Cross-app state:** scene keys `before:` and `after:`, each a list of
  `{app: <seed app>, call: <function>, args: [...]}`, calling `seed/<app>.py`'s
  `<function>(<AppSeed, admin>, *args)`. `before` runs after sign-in and before the start
  page loads (then `setup()`); `after` runs off camera when the take ends, passed or failed
  (a failing `after` fails the take). Both run in dry runs. Validate checks that the app is
  in `seed:` and that the function exists and takes the arguments. Calls are logged in the
  take's `logs/seed-calls.log` and `meta.json` (`before`, `after`).

  ```yaml
      - id: alloy-launch
        script: ../alloy/scenes/launch.py
        before:
          - {app: gallery, call: set_move, args: [1, 1]}
          - {app: cite, call: set_move}
        after:
          - {app: alloy, call: delete_events}
  ```

- **Seeds of several apps:** `seed:` lists them; `demo-videos render` seeds them in list
  order. Rule `seed-order` wants an app after the apps it links to (above), for example
  `seed: [player, gallery, cite, caster, steamfitter, blueprint, alloy, ghosts, topomojo, gameboard]`.
- **Runtime limit:** `max_runtime_s: 600` (10:00) turns on rule `runtime`. QA still checks
  the real MP4's length.
- **Entry slate:** `slides/platform-entry.html` as the video's first beat, with
  `vars.tagline`, is the entry slate and the title card at once (the Crucible logo and
  wordmark). Anywhere else it's an error; without `tagline` too.
- **Recording lanes:** a scene key `lane: <name>`. With `demo-videos record --parallel N`
  (and `render --parallel N`), scenes of one lane never record at the same time, and lane
  `solo` scenes record one by one, alone, before the rest. Scenes without a lane record
  whenever a slot is free; a video without lanes records exactly as before.
- **QA limits** are in the [QA checklist](video-qa-checklist.md) ("Platform video"):
  runtime 10:00 hard, opening slides at most 40 s, first app screen within 45 s, one chapter
  per step.
