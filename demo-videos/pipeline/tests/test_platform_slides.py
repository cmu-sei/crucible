"""The platform video's slide templates (platform-entry, exercise, phases): they render with
the design's values, reference only files that ship under videos/_shared/slides, and show
exactly the ten apps by phase (docs/reviews/platform/design.md, section 4)."""

import re

import pytest

from demo_videos import slides
from demo_videos.paths import find_root, shared_dir

TEAMS = [{"name": "SOC", "role": "the network"}, {"name": "Plant OT", "role": "the control systems"},
         {"name": "Incident Command", "role": "the decisions"}]
MOVES = [{"number": "1", "focus": "Detection"}, {"number": "2", "focus": "Containment"},
         {"number": "3", "focus": "Recovery"}]
CASES = [
    ("slides/platform-entry.html", {"tagline": "One exercise, from plan to training"}),
    ("slides/exercise.html", {"heading": "Brightwater Steel Works: a ransomware attack", "teams": TEAMS, "moves": MOVES}),
    ("slides/phases.html", {}),
    ("slides/phases.html", {"heading": "Each app has its own walkthrough video"}),
    ("slides/phases.html", {"highlight": "Run"}),
]
_REF = re.compile(r"""(?:src|href)="([^"]+)"|url\(\s*["']?([^"')]+)["']?\s*\)""")


def _shared():
    return shared_dir(find_root())


@pytest.mark.parametrize("name, vars", CASES)
def test_platform_templates_render_offline(name, vars):
    html = slides.slide_html(_shared(), name, vars)
    assert "{{" not in html
    assert 'href="theme.css"' in html and 'href="platform.css"' in html
    for v in vars.values():
        if isinstance(v, str):
            assert v in html
    for a, b in _REF.findall(html):
        ref = a or b
        assert not ref.startswith(("http:", "https:", "//")), ref
        assert (_shared() / "slides" / ref).is_file(), ref
    css = (_shared() / "slides" / "platform.css").read_text(encoding="utf-8")
    assert "@import" not in css and "url(" not in css
    assert "transition" not in css  # the renderer frame-steps animations only


def test_exercise_lists_teams_and_moves():
    html = slides.slide_html(_shared(), "slides/exercise.html", dict(CASES[1][1]))
    for t in TEAMS:
        assert t["name"] in html and t["role"] in html
    for m in MOVES:
        assert m["focus"] in html
    assert "The exercise" in html  # default kicker
    assert "fictional" not in html.lower()


def test_phases_show_the_ten_apps_in_order():
    html = slides.slide_html(_shared(), "slides/phases.html", {})
    phases = re.findall(r'data-phase="(\w+)"', html)
    assert phases == ["plan", "build", "run", "assess", "train"]
    apps = re.findall(r'<li class="app"><img src="logos/([\w.-]+)" alt=""><span>([^<]+)</span>', html)
    assert [a for _, a in apps] == ["Blueprint", "Caster", "Alloy", "Player", "GHOSTS", "Steamfitter",
                                    "Gallery", "CITE", "TopoMojo", "Gameboard"]
    assert "no-heading" in html and 'data-highlight=""' in html
    with_heading = slides.slide_html(_shared(), "slides/phases.html", {"heading": "H", "highlight": "Run"})
    assert "no-heading" not in with_heading and 'data-highlight="Run"' in with_heading
