"""gameboard / play: with the team's session running, soc-1 is on the board, picks the HMI
forensics challenge, starts it (TopoMojo deploys a gamespace with the mock hypervisor), and
answers its three questions from the evidence in the question text: 200 of 200.

Solves a challenge, so setup() rebuilds the video's team at "started" (both players, the
session running; gameboard.ensure_video_team), puts the challenge the admin adds in the game
scene on the board (gameboard.add_extra_spec), and opens the board off camera. Starting a
session takes four confirmations, which said little on camera (reviewer cut). A gamespace draws one
of the challenge's two variants, so run() reads which evidence is on screen and types that
variant's answers; the narration names no file or time."""

import re

from demo_videos import seeding

HMI = "Brightwater HMI forensics"

#: The seeded game (seed/gameboard.py GAME_NAME): a stack can have games of its own, listed first.
GAME = "Brightwater Skills Day"
#: The seeded game's card texts (seed/gameboard.py cardText1 and cardText2): a card shows
#: these, not the game's name or id.
CARD_BADGE = "Brightwater"
CARD_TITLE = "Skills Day"


def _exactly(text):
    return re.compile(rf"^\s*{re.escape(text)}\s*$")


def game_card(page):
    """The seeded game's card on the home page (its first, the Featured one): the one whose
    badge and title are exactly the seeded game's, so a "Skills Day Archive" listed first
    isn't it."""
    return (page.locator(".hover-wrapper")
            .filter(has=page.locator("app-game-card .game-front .cool-badge", has_text=_exactly(CARD_BADGE)))
            .filter(has=page.locator("app-game-card .game-tag-bg h1", has_text=_exactly(CARD_TITLE)))
            .first)


def open_button(page):
    """The Open Game button on the seeded game's card (its overlay shows once it's hovered)."""
    return game_card(page).get_by_role("button", name="Open Game")


def setup(demo, vars):
    gameboard = seeding.module("gameboard")
    s = seeding.app(vars["stack"], "gameboard", log=lambda m: None)
    gameboard.add_extra_spec(s)
    gameboard.ensure_video_team(s, "started", approved=True)
    page = demo.page
    page.reload(wait_until="load")
    game_card(page).hover(force=True)
    open_button(page).click()
    go = page.get_by_role("link", name="Continue to Gameboard")
    demo.wait(go, timeout_s=30)
    go.click()
    demo.wait(page.locator("svg circle").nth(3), timeout_s=30)
    page.wait_for_load_state("networkidle")
    page.evaluate("() => window.scrollTo(0, 0)")
    page.wait_for_timeout(1000)


def on_screen(page, loc):
    """Is the element wholly inside the viewport (as the scene API's hover requires)?"""
    box = loc.bounding_box()
    if box is None:
        return False
    vw, vh = page.evaluate("() => [window.innerWidth, window.innerHeight]")
    return box["x"] >= 0 and box["y"] >= 0 and box["x"] + box["width"] <= vw and box["y"] + box["height"] <= vh


def which(text):
    topomojo = seeding.module("topomojo")
    for v in topomojo.VARIANTS:
        if v.file in text:
            return v
    raise RuntimeError("no known variant's evidence on screen")


def run(demo, vars):
    page = demo.page

    demo.beat("board")
    if demo.dry_run:
        for b in ("deploy", "resources", "answer", "graded"):
            demo.beat(b)
        return
    circles = page.locator("svg circle")
    callout = page.locator(".callout")
    demo.hover(page.get_by_text("Time Remaining", exact=False).first, dwell_s=0.8)
    demo.hover(page.get_by_text("Select a circle on the gameboard below to start playing:", exact=True), dwell_s=0.8)
    hmi = None
    for i in range(circles.count()):
        if not on_screen(page, circles.nth(i)):
            # the board's order follows Gameboard's spec ids, so the admin's extra challenge
            # (low on the board, below the fold) can come first: skip it, don't scroll to it
            continue
        demo.hover(circles.nth(i), dwell_s=0.7)
        if HMI in callout.inner_text():
            hmi = circles.nth(i)
            break
    demo.click(hmi)

    demo.beat("deploy")
    start = page.get_by_role("button", name="Start Challenge")
    with demo.hidden():
        demo.wait(start, timeout_s=20)
    demo.click(start)
    demo.click(page.get_by_role("button", name="Confirm"), submits=True)
    quiz = page.locator("app-gamespace-quiz")
    with demo.hidden():
        demo.wait(page.get_by_text("Gamespace Resources", exact=True), timeout_s=90)
        demo.wait(quiz.locator("input.form-control").first, timeout_s=30)
    box = page.locator(".quizbox")
    demo.hover(box.get_by_role("heading", name=HMI), dwell_s=0.6)
    demo.hover(box.locator("table").first, dwell_s=1.0)

    demo.beat("resources")
    demo.scroll(to=box.locator("app-vm-link").first)
    for name in ("analyst", "eng-ws-03", "hsm-hmi-02"):
        demo.hover(box.locator("app-vm-link").filter(has_text=name), dwell_s=0.5)

    v = which(box.inner_text())
    demo.beat("answer")
    code = box.locator("pre").first
    demo.scroll(to=quiz.locator("input.form-control").nth(1))
    demo.hover(code, dwell_s=1.5)
    inputs = quiz.locator("input.form-control")
    for i, answer in enumerate((v.file, v.source, v.started)):
        demo.scroll(to=inputs.nth(i))
        demo.type(inputs.nth(i), answer)

    demo.beat("graded")
    submit = quiz.get_by_role("button", name="Submit")
    demo.scroll(to=submit)
    demo.click(submit)
    demo.click(quiz.get_by_role("button", name="Confirm"), submits=True)
    score = quiz.get_by_text("200 of 200", exact=False)
    with demo.hidden():
        demo.wait(score, timeout_s=30)
    demo.hover(score, dwell_s=0.8)
    demo.scroll(to=page.locator("app-gameboard-performance-summary"))
    demo.hover(hmi, dwell_s=0.8)
    with demo.keep():
        demo.hover(page.locator("app-gameboard-performance-summary"), dwell_s=1.2)
