"""platform / topomojo-challenge: the challenge editor of the "Brightwater HMI forensics" lab,
scrolled to variant 1's three questions (the TopoMojo video's challenge.py, whose setup()
and helpers this script loads from that file; REUSES puts it in this video's content hash).

That scene's `questions` beat hovers the three questions for about 3 s, which left this
video's 11 s of narration on a frozen still (QA V6): here the pointer stays longer on each
question. setup() scrolls to the questions off camera: the page's header shows the
workspace id, and it was on screen in the scene's fade-in. Nothing is edited."""

import importlib.util
from pathlib import Path

REUSES = ["topomojo/scenes/challenge.py"]

_spec = importlib.util.spec_from_file_location(
    "topomojo_challenge", Path(__file__).resolve().parents[2] / "topomojo" / "scenes" / "challenge.py")
_src = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_src)
variant = _src.variant


def setup(demo, vars):
    _src.setup(demo, vars)
    # off camera: the questions in view, so the page's header (with the workspace id) never is
    variant(demo.page, 1).locator(".question-div").nth(2).scroll_into_view_if_needed()
    demo.page.wait_for_timeout(800)


def run(demo, vars):
    page = demo.page
    questions = variant(page, 1).locator(".question-div")

    demo.beat("questions")
    demo.scroll(to=questions.nth(2))  # already in view (setup)
    for i in range(3):
        demo.hover(questions.nth(i).locator("textarea").first, dwell_s=2.2)
    with demo.keep():
        demo.hover(questions.first.locator("textarea").first, dwell_s=1.0)
