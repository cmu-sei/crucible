"""topomojo / challenge: the planner reads the challenge: variant 1's three questions and
their answers, scrolled to the middle of the screen, then variant 2's answers. The question
detail form stays closed (a reviewer cut: it said little).

Reads only; setup() puts the seeded challenge back in case a take of another video or a
person changed it."""

from demo_videos import seeding

WS = "1a4a0021b0d952aab768961457b0c925"


def field(page, label):
    """The input or textarea right after a form label."""
    return page.get_by_text(label, exact=True).locator("xpath=following::*[self::input or self::textarea][1]")


def prepare(demo, section):
    """Off camera: side panel closed (TopoMojo remembers it in localStorage), the page
    loaded, the janitor notice dismissed."""
    page = demo.page
    page.evaluate("localStorage.setItem('topomojo.sidebar.open', 'false')")
    page.goto(page.url.split("/topo/")[0] + f"/topo/{WS}/{section}", wait_until="load")
    demo.wait(page.get_by_role("heading", name="Brightwater HMI forensics"), timeout_s=30)
    page.wait_for_load_state("networkidle")
    close = page.locator("alert button.close, alert button[aria-label='Close']")
    if close.count():
        close.first.click()
    page.wait_for_timeout(1000)


def variant(page, n):
    return page.locator("app-variant-form").nth(n - 1)


def setup(demo, vars):
    topomojo = seeding.module("topomojo")
    s = seeding.app(vars["stack"], "topomojo", log=lambda m: None)
    topomojo.workspace(s)
    prepare(demo, "challenge")
    demo.wait(variant(demo.page, 1).locator(".question-div textarea").first, timeout_s=30)


def run(demo, vars):
    page = demo.page
    v1 = variant(page, 1)
    questions = v1.locator(".question-div")

    demo.beat("questions")
    # the three questions in the middle of the screen, not on its bottom edge (reviewer)
    demo.scroll(to=questions.nth(1), center=True)
    for i in range(3):
        demo.hover(questions.nth(i).locator("textarea").first, dwell_s=0.6)

    demo.beat("answers")
    for i in range(3):
        demo.hover(questions.nth(i).get_by_placeholder("answer"), dwell_s=0.6)

    demo.beat("variants")
    v2 = variant(page, 2)
    q2 = v2.locator(".question-div")
    # wheel over an answer field: a textarea under the pointer would take the wheel itself.
    # The question detail stays closed (reviewer: it said little).
    demo.scroll(questions.nth(2).get_by_placeholder("answer"), to=q2.nth(1), center=True)
    for i in range(3):
        demo.hover(q2.nth(i).get_by_placeholder("answer"), dwell_s=0.6)
    with demo.keep():
        demo.hover(q2.nth(2).get_by_placeholder("answer"), dwell_s=1.0)
