"""Revision 3 rules (demo_videos.rules): each rule's positive and negative cases, the per-beat
opt-out, converted vs. not-yet-converted videos, and `validate --strict`."""

import copy
import shutil

import pytest
import yaml

from demo_videos import cli, rules
from demo_videos.manifest import check_video_file, discover, parse_video, validate_video

from .conftest import FIXTURES, REPO


def selftest():
    return yaml.safe_load((FIXTURES / "_selftest/video.yaml").read_text())


def old_style(d):
    """The selftest turned into a video not yet on the Revision 3 slides (title card without a
    logo, no entry slate or outro, the old closing card)."""
    d["scenes"] = [s for s in d["scenes"] if s["id"] != "outro"]
    title = d["scenes"][0]
    title["beats"] = [b for b in title["beats"] if b["id"] != "entry"]
    title["beats"][0]["vars"].pop("logo")
    d["closing"] = {"text": "Bye.", "links": [{"label": "Docs", "url": "https://cmu-sei.github.io/crucible/"}]}


def beat(d, scene, beat_id):
    return next(b for b in next(s for s in d["scenes"] if s["id"] == scene)["beats"] if b["id"] == beat_id)


def issues(d):
    video, parsed = parse_video(d, "video.yaml", FIXTURES / "_selftest/video.yaml")
    return parsed + validate_video(video, REPO, "video.yaml")


def ruled(d, rule):
    return [i for i in issues(d) if i.rule == rule]


def with_text(text, *, old=False, where=("shift-log", "overview"), allow=None):
    d = selftest()
    if old:
        old_style(d)
    b = beat(d, *where)
    b["text"] = text
    if allow is not None:
        b["allow"] = allow
    return d


# -- text rules: positive and negative cases ---------------------------------------------

POSITIVE = [
    ("made-up", "The example is Brightwater Steel Works, a made-up steel mill."),
    ("made-up", "An NPC is the made up person behind a machine."),
    ("made-up", "Made‑up names only."),  # non-breaking hyphen
    ("learner", "Each learner gets a private copy."),
    ("learner", "This is where learners run them."),
    ("learner", "The learner's gamespace."),
    ("fictional-example", "Brightwater Steel Works, an imaginary steel mill, is the example."),
    ("fictional-example", "The example is a fake company."),
    ("fictional-example", "Brightwater is a fictional company."),
    ("fictional-example", "Brightwater, a fictitious steelworks."),
    ("stack-caveat", "This demo has no hypervisor, so each host is a null resource."),
    ("stack-caveat", "The stack has no hypervisor for VMs."),
    ("stack-caveat", "There's no real hypervisor here."),
    ("stack-caveat", "In a real exercise, each VM runs a client."),
    ("stack-caveat", "In a real case the analyst would see the console."),
    ("stack-caveat", "On a real range, the same file would build virtual machines."),
    ("stack-caveat", "In this demo stack the launch stops here."),
    ("stack-caveat", "The machines are mocked."),
    ("stack-caveat", "TopoMojo uses vMock for its machines."),
    ("stack-caveat", "Here they're simulated, so the console stays blank."),
    ("stack-caveat", "The machines are simulated and their consoles show nothing."),
    ("stack-caveat", "There are no real machines."),
    ("stack-caveat", "We don't have a hypervisor."),
    ("stack-caveat", "StackStorm isn't deployed, so the task fails."),
    ("stack-caveat", "With VMs, this would work."),
    ("stack-caveat", "The push can't run here."),
    ("stack-caveat", "This demo stack can't run the push, so we stop here."),
]

NEGATIVE = [
    "The example is a ransomware exercise at Brightwater Steel Works, a fictional steel mill.",
    "The team is made up of three analysts.",  # "made up of" is ordinary English
    "Each player gets a private copy, and players see only their own.",
    "Brightwater Steel Works is a large steel mill.",
    "GHOSTS fills an exercise network with simulated people doing their jobs.",
    "Simulated users browse, send email and write documents.",
    "Plan shows what would change; apply builds it.",  # describing plan without running it
    "A mock exercise runs before the real one.",
    "We don't have to wait: the task starts on a timer.",
    "Incident Command has no machines to look after, so it only gets Gallery and CITE.",
    "It shows a placeholder name until the team is named.",
    "Clients run on the exercise network's VMs and check in here.",
    "The real power of a timeline is in its timing.",
]


@pytest.mark.parametrize("rule, text", POSITIVE)
def test_text_rule_matches(rule, text):
    assert rule in [r for r, *_ in rules.match_text(text)], rules.match_text(text)


@pytest.mark.parametrize("text", NEGATIVE)
def test_text_rule_ignores_ordinary_narration(text):
    assert rules.match_text(text) == []


@pytest.mark.parametrize("rule, text", [
    ("made-up", "Brightwater, a made-up steel mill."),
    ("learner", "The learner signs in."),
    ("fictional-example", "Brightwater, an invented steel mill."),
])
def test_wording_rules_are_errors_for_every_video(rule, text):
    for old in (False, True):
        found = ruled(with_text(text, old=old), rule)
        assert found and all(i.level == "error" for i in found), (old, found)


def test_stack_caveat_error_when_converted_warning_otherwise():
    text = "This demo has no hypervisor, so the list stays empty."
    new = ruled(with_text(text), "stack-caveat")
    old = ruled(with_text(text, old=True), "stack-caveat")
    assert new and all(i.level == "error" for i in new)
    assert old and all(i.level == "warning" for i in old)


def test_message_names_the_beat_and_the_rule():
    [i, *_] = ruled(with_text("This demo has no hypervisor."), "stack-caveat")
    assert "scenes[1] (shift-log).beats[0] (overview)" in i.where
    assert i.message.startswith("[stack-caveat] beat shift-log/overview: narration says")
    assert "Revision 3 rule 1" in i.message


def test_slide_text_is_checked():
    d = selftest()
    beat(d, "title", "card")["vars"]["tagline"] = "A lab for learners"
    [i] = ruled(d, "learner")
    assert i.level == "error" and "slide text vars.tagline" in i.message


def test_closing_text_is_checked():
    d = selftest()
    old_style(d)
    d["closing"]["text"] = "Labs for every learner."
    [i] = ruled(d, "learner")
    assert i.where.endswith("closing") and i.level == "error"


# -- the opt-out ------------------------------------------------------------------------


def test_allow_suppresses_one_rule_in_one_beat():
    text = "Here they're simulated, and each learner sees them."
    d = with_text(text, allow=[{"rule": "stack-caveat", "reason": "GHOSTS simulates users; not a caveat"}])
    assert ruled(d, "stack-caveat") == []
    assert ruled(d, "learner")  # other rules still apply
    other = with_text("Here they're simulated.", where=("shift-log", "result"),
                      allow=None)
    beat(other, "shift-log", "overview")["allow"] = [{"rule": "stack-caveat", "reason": "x"}]
    assert ruled(other, "stack-caveat")  # the allow is per beat


@pytest.mark.parametrize("allow, message", [
    ([{"rule": "stack-caveat"}], "missing required key 'reason'"),
    ([{"rule": "stack-caveat", "reason": "  "}], "needs a reason"),
    (["stack-caveat"], "the reason is required"),
    ([{"rule": "outro-text", "reason": "x"}], "unknown rule 'outro-text'"),
    ({"rule": "stack-caveat"}, "'allow' must be a list"),
])
def test_allow_needs_a_known_rule_and_a_reason(allow, message):
    found = [str(i) for i in issues(with_text("This demo has no hypervisor.", allow=allow)) if i.level == "error"]
    assert any(message in i for i in found), found


def test_unused_allow_is_a_warning():
    d = with_text("An ordinary line.", allow=[{"rule": "stack-caveat", "reason": "x"}])
    found = [str(i) for i in issues(d)]
    assert any("warning: allow: 'stack-caveat' suppresses nothing" in i for i in found), found


# -- structure rules --------------------------------------------------------------------


def test_converted_selftest_is_clean():
    assert issues(selftest()) == []


@pytest.mark.parametrize("rule", rules.STRUCTURE_RULES)
def test_structure_rules_warn_for_old_videos(rule):
    d = selftest()
    old_style(d)
    if rule == "outro-text":
        d["scenes"].append({"id": "outro", "title": "Learn more", "kind": "slide", "budget_s": 5, "beats": [
            {"id": "outro", "template": "slides/outro.html", "vars": {"recap": ["a", "b"]}, "text": "Docs."}]})
        d.pop("closing")
        d["scenes"][0]["beats"][0]["vars"]["logo"] = "crucible.svg"
        found = ruled(d, rule)  # always a warning: the template ignores the recap
        assert found and all(i.level == "warning" for i in found), issues(d)
        return
    found = ruled(d, rule)
    assert found and all(i.level == "warning" for i in found), issues(d)


@pytest.mark.parametrize("mutate, rule", [
    (lambda d: d["scenes"][0]["beats"].pop(0), "entry-slate"),
    (lambda d: d["scenes"][0]["beats"].pop(1), "title-card"),
    (lambda d: d["scenes"][0]["beats"][1]["vars"].pop("logo"), "title-card"),
    (lambda d: d["scenes"].append(d["scenes"].pop(1)), "outro"),
    (lambda d: d["scenes"].pop(), "outro"),
    (lambda d: d.update(closing={"text": "Bye."}), "closing-card"),
])
def test_structure_rules_are_errors_when_converted(mutate, rule):
    d = selftest()
    mutate(d)
    found = ruled(d, rule)
    assert found and all(i.level == "error" for i in found), issues(d)


@pytest.mark.parametrize("vars_", [{"recap": ["a", "b"]}, {"docs_url": "cmu-sei.github.io/crucible"},
                                   {"app": "Gallery", "recap": ["a"], "docs_url": "x"}])
def test_outro_text_is_a_warning_even_when_converted(vars_):
    """outro-text: the logo-only outro ignores recap and docs_url, so a video that still sets
    them renders the same slide: a warning (an error under --strict), never an error."""
    d = selftest()
    beat(d, "outro", "outro")["vars"] = vars_
    found = ruled(d, "outro-text")
    assert len(found) == 1 and found[0].level == "warning", issues(d)
    assert "remove vars" in found[0].message and "ignored" in found[0].message
    assert [i for i in issues(d) if i.level == "error"] == []
    assert [i.level for i in cli.strict(found)] == ["error"]


@pytest.mark.parametrize("vars_", [
    {"recap": ["Crucible Framework"]},             # the caption's words, as a recap: still a recap
    {"caption": "Brightwater Steel"},              # per-video caption
    {"caption": "Crucible Framework", "recap": ["Score each move."]},
    {"subtitle": "Learn more at the docs"},        # any other var that would be text
    {"caption": ["Crucible", "Framework"]},
])
def test_outro_text_rejects_any_per_video_text(vars_):
    """The outro's only text is the template's fixed caption: a recap, a caption of the
    video's own or any other var is outro-text (a warning, an error under --strict)."""
    d = selftest()
    beat(d, "outro", "outro")["vars"] = {"app": "Gallery", **vars_}
    found = ruled(d, "outro-text")
    assert len(found) == 1 and found[0].level == "warning", issues(d)
    assert "Crucible Framework" in found[0].message  # names the built-in caption
    assert [i.level for i in cli.strict(found)] == ["error"]


@pytest.mark.parametrize("vars_", [{"app": "Gallery"}, {"app": "Gallery", "recap": []}, {},
                                   {"app": "Gallery", "caption": "Crucible Framework"},
                                   {"caption": " Crucible  Framework "}])
def test_quiet_outro_is_fine(vars_):
    """The built-in caption "Crucible Framework" is allowed: it needs no var, and a var that
    only repeats it is tolerated (the template shows the same caption either way)."""
    assert rules.OUTRO_CAPTION == "Crucible Framework"
    d = selftest()
    beat(d, "outro", "outro")["vars"] = vars_
    assert ruled(d, "outro-text") == []


# -- the CLI: validate and validate --strict ----------------------------------------------


def _add(repo, name, mutate):
    src = repo / "videos/_selftest"
    dest = repo / "videos" / name
    shutil.copytree(src, dest)
    d = yaml.safe_load((dest / "video.yaml").read_text())
    d["id"] = name
    mutate(d)
    (dest / "video.yaml").write_text(yaml.safe_dump(d, sort_keys=False))
    return dest


def test_strict_turns_rule_warnings_into_errors(repo, capsys):
    def old_with_caveat(d):
        old_style(d)
        beat(d, "shift-log", "overview")["text"] = "This demo has no hypervisor."

    dest = _add(repo, "oldvid", old_with_caveat)
    assert cli.main(["validate", str(dest)]) == 0
    out = capsys.readouterr()
    assert "warning: [stack-caveat]" in out.err and "OK: 1 video(s), 1 valid" in out.out
    assert cli.main(["validate", "--strict", str(dest)]) == 1
    out = capsys.readouterr()
    for rule in ("stack-caveat", "entry-slate", "title-card", "outro", "closing-card"):
        assert f"error: [{rule}]" in out.err, rule
    assert "[--strict]" in out.err and "validate (strict): FAILED: 1 video(s), 0 valid" in out.out


def test_strict_leaves_other_warnings_alone(repo, capsys):
    assert cli.main(["validate", "--strict"]) == 0  # the selftest is fully converted
    issue = cli.strict([cli.Issue("warning", "x", "non-literal beat id"),
                        cli.Issue("warning", "x", "[outro] ...", "outro")])
    assert [i.level for i in issue] == ["warning", "error"]


def test_every_repo_video_passes_non_strict():
    """CI: videos not yet converted pass with warnings only."""
    for f in discover(REPO):
        _, found = check_video_file(f, REPO)
        assert not [str(i) for i in found if i.level == "error"], f


def test_no_repo_video_says_made_up_or_learner():
    for f in discover(REPO):
        _, found = check_video_file(f, REPO)
        assert not [i for i in found if i.rule in ("made-up", "learner", "fictional-example")], f


def test_converted_repo_videos_pass_strict():
    """Every video already on the Revision 3 slides passes --strict."""
    for f in discover(REPO):
        video, found = check_video_file(f, REPO)
        if video is not None and rules.converted(video):
            assert not [str(i) for i in cli.strict(found) if i.level == "error"], f


def test_rule_ids_are_documented():
    guide = (REPO / "docs/video-authoring.md").read_text()
    checklist = (REPO / "docs/video-qa-checklist.md").read_text()
    for rule in rules.RULE_IDS:
        assert f"`{rule}`" in guide, rule
        assert f"`{rule}`" in checklist, rule


def test_copy_is_unchanged():
    # the helpers above must not mutate the cached selftest
    a = selftest()
    b = copy.deepcopy(a)
    issues(a)
    assert a == b


def test_alongside_entry_slate_counts_as_the_entry_slate():
    """slides/entry-alongside.html (an app alongside Crucible, GraySpace) satisfies entry-slate."""
    d = selftest()
    d["scenes"][0]["beats"][0]["template"] = rules.ALONGSIDE_ENTRY_TEMPLATE
    assert ruled(d, "entry-slate") == []
    assert issues(d) == []
    d["scenes"][0]["beats"][0]["vars"].pop("app")
    assert any("needs vars.app" in i.message for i in issues(d))
