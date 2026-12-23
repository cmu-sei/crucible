"""platform / gameboard-play: soc-1's team session is started off camera; the HMI forensics
challenge is picked on the board, started (TopoMojo deploys a gamespace with the mock
hypervisor) and answered from the evidence in the question text: 200 of 200 (the Gameboard
video's play.py, whose setup() and helpers this script loads from that file; REUSES puts it
in this video's content hash).

What changes, and why:
- `answer`: the first answer is typed on camera and the other two off camera; typing all
  three ran 15 s under a 3 s line (past the 2x cap).
- `graded` ends on the 200 of 200 score, without play.py's pass over the board (past 2x).
The gamespace's machine links (play.py's `resources`) are never hovered."""

import importlib.util
from pathlib import Path

REUSES = ["gameboard/scenes/play.py"]

_spec = importlib.util.spec_from_file_location(
    "gameboard_play", Path(__file__).resolve().parents[2] / "gameboard" / "scenes" / "play.py")
_src = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_src)
on_screen, which, HMI = _src.on_screen, _src.which, _src.HMI


def setup(demo, vars):
    _src.setup(demo, vars)  # the session running and the board open, off camera
    demo.page.wait_for_timeout(500)


def run(demo, vars):
    page = demo.page
    circles = page.locator("svg circle")
    callout = page.locator(".callout")

    demo.beat("board")
    demo.hover(page.get_by_text("Brightwater Skills Day", exact=True).first, dwell_s=1.0)
    demo.hover(page.get_by_text("Select a circle on the gameboard below to start playing:", exact=True), dwell_s=0.8)
    hmi = None
    for i in range(circles.count()):
        if not on_screen(page, circles.nth(i)):
            continue  # the admin's extra challenge sits below the fold (play.py)
        demo.hover(circles.nth(i), dwell_s=0.7)
        if HMI in callout.inner_text():
            hmi = circles.nth(i)
            break
    if hmi is None:
        raise RuntimeError("the HMI forensics challenge isn't on the board")
    demo.click(hmi)

    demo.beat("deploy")
    start = page.get_by_role("button", name="Start Challenge")
    with demo.hidden():
        demo.wait(start, timeout_s=20)
    demo.click(start)
    demo.click(page.get_by_role("button", name="Confirm"), submits=True)
    quiz = page.locator("app-gamespace-quiz")
    if demo.dry_run:  # nothing deploys: start the remaining beats (non-literal, as in play.py)
        for b in ("answer", "graded"):
            demo.beat(b)
        return
    with demo.hidden():
        demo.wait(page.get_by_text("Gamespace Resources", exact=True), timeout_s=90)
        demo.wait(quiz.locator("input.form-control").first, timeout_s=30)
    box = page.locator(".quizbox")
    demo.hover(box.get_by_role("heading", name=HMI), dwell_s=0.6)
    demo.hover(box.locator("table").first, dwell_s=1.0)

    v = which(box.inner_text())
    demo.beat("answer")
    inputs = quiz.locator("input.form-control")
    demo.scroll(to=inputs.nth(1))
    demo.type(inputs.nth(0), v.file)
    with demo.hidden():  # Playwright's fill(): the scene API's type() needs its target on screen
        for i, answer in ((1, v.source), (2, v.started)):
            inputs.nth(i).fill(answer)
            demo.page.wait_for_timeout(300)
    demo.scroll(to=inputs.nth(2))
    demo.hover(inputs.nth(2), dwell_s=0.6)

    demo.beat("graded")
    submit = quiz.get_by_role("button", name="Submit")
    demo.scroll(to=submit)
    demo.click(submit)
    demo.click(quiz.get_by_role("button", name="Confirm"), submits=True)
    score = quiz.get_by_text("200 of 200", exact=False)
    with demo.hidden():
        demo.wait(score, timeout_s=30)
    with demo.keep():
        demo.hover(score, dwell_s=1.5)
