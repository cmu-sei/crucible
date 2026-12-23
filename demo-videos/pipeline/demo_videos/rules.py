"""Revision 3 rules: the reviewer's feedback, enforced by `demo-videos validate`.

docs/video-authoring.md ("Revision 3") is the source. Every finding carries a rule id, and its message names the beat
and the rule.

Text rules (narration `text`, slide `vars` strings and the old `closing` text):

- `made-up`            error for every video: say "fictional", never "made-up" (rule 3);
- `learner`            error for every video: say "player", never "learner" (rule 3);
- `fictional-example`  error for every video: the example is "a fictional steel mill", not
                       "an imaginary steel mill", "a fake company", "a fictional company"...;
- `stack-caveat`       caveats about what the stack lacks (rule 1): an error in a video on the
                       Revision 3 slides, a warning in one not yet converted.

Structure rules (Revision 3 slides, rule 5), errors in a converted video, warnings otherwise
(except `outro-text`, below):

- `entry-slate`   the video starts with slides/entry.html;
- `title-card`    it has slides/title.html with the app's logo (vars.logo);
- `outro`         it ends with slides/outro.html;
- `outro-text`    the outro carries no per-video text: no recap, no URL, no other var
                  (vars.app only). Its only text is the template's fixed caption
                  "Crucible Framework" (OUTRO_CAPTION), which needs no var (`caption`
                  set to exactly that is tolerated; anything else is flagged). Always a
                  warning (the template ignores those vars), an error under --strict;
- `closing-card`  no deprecated `closing:` card.

The platform video (a video about Crucible itself, docs/video-authoring.md "Platform video")
may start with slides/platform-entry.html (PLATFORM_ENTRY_TEMPLATE) instead, and an app that
works alongside Crucible rather than being part of it (GraySpace) with
slides/entry-alongside.html (ALONGSIDE_ENTRY_TEMPLATE), which counts as the entry slate: the entry slate
and the title card in one, so it satisfies both `entry-slate` and `title-card`. It must be
the first beat and needs vars.tagline.

Video rules, only for a video that opts in:

- `runtime`     with `max_runtime_s`: the estimated runtime (narration at WORDS_PER_SECOND,
                holds, SCENE_OVERHEAD_S per scene, the budget check's estimate) over it is a
                warning, an error under --strict; a `budget_total_s` over it is an error;
- `seed-order`  (demo_videos.manifest, demo_videos.seeding.SEED_AFTER) an app listed in
                `seed:` before an app it links to: a warning, an error under --strict.

A video counts as converted ("on the Revision 3 slides") once it uses slides/entry.html or
slides/outro.html, or has no `closing:`. `demo-videos validate --strict` (final checks) turns
every warning of these rules into an error.

Opt-out, per beat, for a genuine false positive of a text rule:

    allow:
      - rule: stack-caveat
        reason: "simulated" here is GHOSTS's feature, not a caveat about the stack

The reason is required. An `allow` that suppresses nothing is a warning.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Iterator

if TYPE_CHECKING:
    from .manifest import Beat, Video

ENTRY_TEMPLATE = "slides/entry.html"
#: The entry slate for an app that works alongside Crucible rather than being part of it
#: (GraySpace): "<app> works alongside the Crucible framework". It counts as the entry slate.
ALONGSIDE_ENTRY_TEMPLATE = "slides/entry-alongside.html"
ENTRY_TEMPLATES = (ENTRY_TEMPLATE, ALONGSIDE_ENTRY_TEMPLATE)
TITLE_TEMPLATE = "slides/title.html"
OUTRO_TEMPLATE = "slides/outro.html"
#: The platform video's entry slate, which is also its title card (rule 5, "Platform video").
PLATFORM_ENTRY_TEMPLATE = "slides/platform-entry.html"

#: The outro's only text: a fixed part of slides/outro.html, the same in every video (the
#: reviewer, Revision 3). A test checks the template shows exactly this.
OUTRO_CAPTION = "Crucible Framework"

#: Outro vars that put no text on screen. Anything else is `outro-text`, except `caption`
#: when it repeats the built-in caption exactly (the template ignores it either way).
OUTRO_QUIET_VARS = {"app"}

_DASH = "[-‐‑‒– ]"
_APOS = "['’]"

#: (label, pattern) per rule. Case-insensitive, matched on whitespace-normalized text.
MADE_UP = [("made-up", rf"\bmade{_DASH}up\b(?!\s+(of|for|by|with|from)\b)")]
LEARNER = [("learner", rf"\blearners?({_APOS}s?)?\b")]
_FAKE = ("made-up|made up|imaginary|invented|fake|pretend|hypothetical|fictitious|fictive|"
         "notional|mock|dummy|sample|example|demo|simulated|fantasy")
_PLACE = r"steel\s*(mill|works|plant|company|maker|producer)s?|steelworks|mill|company|plant|factory|manufacturer|business|firm"
FICTIONAL_EXAMPLE = [
    ("a <fake> steel mill", rf"\b(a|an)\s+({_FAKE})\s+({_PLACE})\b"),
    ("fictional company", rf"\bfictional\s+(company|steel\s*(works|plant|company|maker|producer)|steelworks|business|firm|manufacturer)\b"),
]
#: Tuned against every video in the repo (docs/video-authoring.md lists the hits). Words that
#: are ordinary narration in some app ("simulated users" in GHOSTS, "would" in a plan
#: explanation, "a mock exercise") are only matched in the phrases that make them a caveat.
STACK_CAVEAT = [
    ("no hypervisor", r"\b(no|without an?|lacks an?|has no) (real )?hypervisors?\b"),
    ("in a real exercise", r"\b(in|on|for|with) a real (exercise|case|range|deployment|network|event|stack|environment|setup|system)\b"),
    ("a real one", r"\b(in|on|with) (a )?real (VMs?|vee ems?|machines?|hardware)\b"),
    ("demo stack", r"\b(this|the|our) demo\b|\bdemo (stack|environment|setup|instance|install)\b"),
    ("this stack", r"\bthis stack\b|\bthe stack (has|had|doesn['’]t|does not|can['’]t|cannot|lacks|runs without|isn['’]t|is not)\b"),
    ("mock", r"\bmock(s|ed)?\b(?![- ](up|ups|exercise|exercises|drill|drills|incident|incidents|attack|attacks|scenario|scenarios)\b)|\bvmock\b"),
    ("simulated machines", r"\bsimulated (VMs?|vee ems?|machines?|consoles?|hypervisors?|hardware|stack)\b"
                           r"|\b(VMs?|vee ems?|machines?|consoles?|they|it)( a|['’]re|['’]s| are| is)( all| only)? simulated\b"
                           r"|\bsimulated here\b|\bsimulates (one|them|a VM|a machine|the (VMs?|machines?))\b"),
    ("no real VMs", r"\bno real (VMs?|vee ems?|machines?|hardware|network|range)\b|\b(stack|demo|setup|environment|install) (has|had) no (VMs?|vee ems?|machines?|client VMs?)\b"),
    ("we don't have", rf"\bwe (don{_APOS}t|do not|didn{_APOS}t) have\b(?! to\b)"),
    ("isn't deployed", rf"\b(isn{_APOS}t|is not|aren{_APOS}t|are not|wasn{_APOS}t|not) (deployed|installed|connected|set up)\b"
                       rf"|\b(isn{_APOS}t|is not|aren{_APOS}t|are not) available here\b"),
    ("would work", r"\bwould (normally |usually |really )?work\b"),
    ("can't run here", rf"\b(can{_APOS}t|cannot|doesn{_APOS}t|does not|won{_APOS}t|couldn{_APOS}t) (run|work|happen|connect|start|show)( it| them| that)? here\b"),
    ("can't run the …", rf"\b(can{_APOS}t|cannot) (run|show|do) the (push|launch|apply|plan|console)\b"),
]

#: rule id -> (patterns, always an error, what to do)
TEXT_RULES: dict[str, tuple[list[tuple[str, str]], bool, str]] = {
    "made-up": (MADE_UP, True, 'say "fictional" ("a fictional steel mill"), never "made-up" (Revision 3 rule 3)'),
    "learner": (LEARNER, True, 'say "player", never "learner" (Revision 3 rule 3)'),
    "fictional-example": (FICTIONAL_EXAMPLE, True, 'describe the example as "a fictional steel mill" (Revision 3 rule 3)'),
    "stack-caveat": (STACK_CAVEAT, False, "never explain a failure or what the stack lacks: cut the beat or show something that works (Revision 3 rule 1)"),
}
STRUCTURE_RULES = ("entry-slate", "title-card", "outro", "outro-text", "closing-card")
VIDEO_RULES = ("runtime", "seed-order")
RULE_IDS = tuple(TEXT_RULES) + STRUCTURE_RULES + VIDEO_RULES
#: Rules whose warnings `validate --strict` makes errors.
STRICT_RULES = frozenset(RULE_IDS)


@dataclass
class Finding:
    rule: str
    error: bool  # False: a warning (an error under --strict)
    loc: str  # manifest location, e.g. "scenes[2] (play).beats[1] (mock)"
    message: str


def converted(video: Video) -> bool:
    """True once a video is on the Revision 3 slides."""
    used = {b.template for s in video.scenes for b in s.beats if s.kind == "slide"}
    return bool(used & {*ENTRY_TEMPLATES, OUTRO_TEMPLATE, PLATFORM_ENTRY_TEMPLATE}) or video.closing is None


def texts(beat: Beat) -> Iterator[tuple[str, str]]:
    """(what, text) for a beat's narration and slide text."""
    if beat.text.strip():
        yield "narration", beat.text
    for key, val in _strings(beat.vars):
        yield f"slide text vars.{key}", val


def _strings(value: Any, key: str = "") -> list[tuple[str, str]]:
    if isinstance(value, str):
        return [(key, value)]
    if isinstance(value, dict):
        return [x for k, v in value.items() for x in _strings(v, f"{key}.{k}" if key else str(k))]
    if isinstance(value, list):
        return [x for i, v in enumerate(value) for x in _strings(v, f"{key}[{i}]")]
    return []


def match_text(text: str) -> list[tuple[str, str, str]]:
    """(rule, label, matched words) for every text-rule hit in one text."""
    flat = " ".join(text.split())
    out = []
    for rule, (patterns, _, _) in TEXT_RULES.items():
        for label, pat in patterns:
            m = re.search(pat, flat, re.IGNORECASE)
            if m:
                out.append((rule, label, m.group(0)))
    return out


def _quote(text: str, words: str, width: int = 90) -> str:
    flat = " ".join(text.split())
    i = flat.lower().find(words.lower())
    if len(flat) <= width or i < 0:
        return flat if len(flat) <= width else flat[: width - 1] + "…"
    start = max(0, i - (width - len(words)) // 2)
    snippet = flat[start: start + width]
    return ("…" if start else "") + snippet + ("…" if start + width < len(flat) else "")


def check(video: Video) -> tuple[list[Finding], list[tuple[str, str]]]:
    """Findings for a video, and plain warnings `(loc, message)` about its `allow` entries.
    Malformed `allow` entries are reported by the manifest parser."""
    conv = converted(video)
    out: list[Finding] = []
    allow_notes: list[tuple[str, str]] = []

    def text_finding(rule: str, loc: str, where: str, what: str, label: str, words: str, text: str) -> Finding:
        _, always, advice = TEXT_RULES[rule]
        error = always or conv
        tail = "" if error else " (a warning until the video is on the Revision 3 slides; an error under --strict)"
        return Finding(rule, error, loc, f"[{rule}] beat {where}: {what} says {words!r} ({label}): {advice}: "
                                         f"\"{_quote(text, words)}\"{tail}")

    for si, scene in enumerate(video.scenes):
        for bi, beat in enumerate(scene.beats):
            loc = f"scenes[{si}] ({scene.id}).beats[{bi}] ({beat.id})"
            where = f"{scene.id}/{beat.id}"
            allowed = {a.rule for a in beat.allow}
            used: set[str] = set()
            for what, text in texts(beat):
                for rule, label, words in match_text(text):
                    if rule in allowed:
                        used.add(rule)
                        continue
                    out.append(text_finding(rule, loc, where, what, label, words, text))
            for rule in sorted(allowed - used):
                allow_notes.append((loc, f"allow: {rule!r} suppresses nothing in beat {where}: remove it"))
    if video.closing is not None and video.closing.text.strip():
        for rule, label, words in match_text(video.closing.text):
            out.append(text_finding(rule, "closing", "closing", "closing card text", label, words, video.closing.text))

    out += _structure(video, conv)
    out += _runtime(video)
    return out, allow_notes


def estimated_runtime_s(video: Video) -> float:
    """The video's estimated runtime: every scene's `estimated_s()` (the budget check's
    estimate: narration at WORDS_PER_SECOND, holds, SCENE_OVERHEAD_S per scene)."""
    return sum(s.estimated_s() for s in video.scenes)


def _runtime(video: Video) -> list[Finding]:
    """Rule `runtime`, for a video with `max_runtime_s` (the platform video: 600)."""
    limit = video.max_runtime_s
    if limit is None or limit <= 0:
        return []
    out = []
    if video.budget_total_s > limit:
        out.append(Finding("runtime", True, "budget_total_s",
                           f"[runtime] budget_total_s {video.budget_total_s:g} s is over max_runtime_s {limit:g} s"))
    est = estimated_runtime_s(video)
    if est > limit:
        out.append(Finding("runtime", False, "max_runtime_s",
                           f"[runtime] the estimated runtime is {est:.0f} s ({est // 60:.0f}:{est % 60:02.0f}), over "
                           f"max_runtime_s {limit:g} s: cut narration or scenes (a warning, an error under --strict)"))
    return out


def _structure(video: Video, conv: bool) -> list[Finding]:
    out: list[Finding] = []
    tail = "" if conv else " (a warning until the video is on the Revision 3 slides; an error under --strict)"

    def add(rule: str, loc: str, msg: str) -> None:
        out.append(Finding(rule, conv, loc, f"[{rule}] {msg} (docs/video-authoring.md, Revision 3 rule 5){tail}"))

    slides = [(si, bi, s, b) for si, s in enumerate(video.scenes) for bi, b in enumerate(s.beats)
              if s.kind == "slide" and b.template]
    first = video.scenes[0] if video.scenes else None
    last = video.scenes[-1] if video.scenes else None

    platform = [(si, bi, s, b) for si, bi, s, b in slides if b.template == PLATFORM_ENTRY_TEMPLATE]
    for si, bi, s, b in platform:
        if (si, bi) != (0, 0):
            out.append(Finding("entry-slate", True, f"scenes[{si}] ({s.id}).beats[{bi}] ({b.id})",
                               f"[entry-slate] beat {s.id}/{b.id}: {PLATFORM_ENTRY_TEMPLATE} is the entry slate and "
                               "title card: it must be the first beat of the video"))
    platform_first = bool(platform) and (platform[0][0], platform[0][1]) == (0, 0)

    # entry-slate
    if platform_first:
        pass
    elif not any(b.template in ENTRY_TEMPLATES for *_, b in slides):
        add("entry-slate", "scenes", f"the video has no Crucible entry slate: start with a slide scene whose first beat uses {ENTRY_TEMPLATE}")
    elif first is None or first.kind != "slide" or not first.beats or first.beats[0].template not in ENTRY_TEMPLATES:
        add("entry-slate", "scenes[0]", f"the first beat of the video must be the Crucible entry slate ({ENTRY_TEMPLATE})")

    # title-card
    titles = [(si, bi, s, b) for si, bi, s, b in slides if b.template == TITLE_TEMPLATE]
    if not titles and not platform_first:
        add("title-card", "scenes", f"the video has no title card: add a beat using {TITLE_TEMPLATE} with vars.logo (the app's logo)")
    for si, bi, s, b in titles:
        if b.vars.get("logo") is None:
            add("title-card", f"scenes[{si}] ({s.id}).beats[{bi}] ({b.id})",
                f"beat {s.id}/{b.id}: the title card needs vars.logo (the app's logo in slides/logos/), shown beside the Crucible logo")

    # outro, outro-text
    outros = [(si, bi, s, b) for si, bi, s, b in slides if b.template == OUTRO_TEMPLATE]
    if not outros:
        add("outro", "scenes", f"the video has no Crucible outro: end with a slide scene using {OUTRO_TEMPLATE}")
    elif last is None or last.kind != "slide" or not last.beats or last.beats[-1].template != OUTRO_TEMPLATE:
        add("outro", f"scenes[{len(video.scenes) - 1}]", f"the last beat of the video must be the Crucible outro ({OUTRO_TEMPLATE})")
    for si, bi, s, b in outros:
        shown = sorted(k for k, v in b.vars.items() if _outro_text(k, v))
        if shown:
            # A warning, never an error (an error under --strict): slides/outro.html ignores
            # every var but `app`, so the video still renders the logo and its fixed caption.
            out.append(Finding(
                "outro-text", False, f"scenes[{si}] ({s.id}).beats[{bi}] ({b.id})",
                f"[outro-text] beat {s.id}/{b.id}: the outro is the Crucible logo and its built-in "
                f"caption \"{OUTRO_CAPTION}\", with no other text: remove vars {', '.join(shown)} "
                "(ignored: the slide renders the logo and the fixed caption only; the pointer to the "
                "documentation is spoken, in the beat's text) (docs/video-authoring.md, Revision 3 "
                "rule 5; a warning, an error under --strict)"))

    # closing-card
    if video.closing is not None:
        add("closing-card", "closing", f"the closing card is deprecated: remove 'closing' and end with a slide scene using {OUTRO_TEMPLATE}")
    return out


def _outro_text(name: str, value: Any) -> bool:
    """Whether an outro var asks for per-video text on the slide (rule `outro-text`)."""
    if name in OUTRO_QUIET_VARS or value in (None, "", [], {}):
        return False
    if name == "caption" and isinstance(value, str) and " ".join(value.split()) == OUTRO_CAPTION:
        return False  # the built-in caption, repeated: harmless
    return True
