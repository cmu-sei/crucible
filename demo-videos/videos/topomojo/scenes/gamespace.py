"""topomojo / gamespace: ot-1 finds the workspace among the gamespaces they can launch,
previews it, starts it (TopoMojo deploys the three VMs), reads the
evidence, answers the three questions with the time wrong, then corrects it and submits
again (100 points).

Creates a gamespace and submits answers, so setup() ends ot-1's gamespaces of this workspace
first. A gamespace draws one of the two variants at random, so run() reads which evidence
is on screen and types that variant's answers; the narration names no file or time."""

from demo_videos import seeding

WS = "1a4a0021b0d952aab768961457b0c925"
NAME = "Brightwater HMI forensics"

HIDE_PRESENCE_JS = """() => {
  const st = document.createElement('style');
  st.id = 'wt-hide-presence';
  st.textContent = 'app-presence-bar { visibility: hidden !important; }';
  document.head.appendChild(st);
}"""
SHOW_PRESENCE_JS = "() => document.getElementById('wt-hide-presence')?.remove()"


def setup(demo, vars):
    topomojo = seeding.module("topomojo")
    s = seeding.app(vars["stack"], "topomojo", log=lambda m: None)
    topomojo.end_gamespaces(s, "ot-1")
    page = demo.page
    page.evaluate("localStorage.setItem('topomojo.sidebar.open', 'false')")
    page.goto(page.url.split("/mojo")[0].split("?")[0].rstrip("/") + "/", wait_until="load")
    demo.wait(page.get_by_role("button", name="Find A Space"), timeout_s=30)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1000)


def which(page):
    """The variant on screen: its answers, the wrong time the player tries first."""
    topomojo = seeding.module("topomojo")
    text = page.locator("app-gamespace-quiz").inner_text()
    for v in topomojo.VARIANTS:
        if v.file in text:
            return v
    raise RuntimeError("no known variant's evidence on screen")


def run(demo, vars):
    page = demo.page
    topomojo = seeding.module("topomojo")
    side = page.locator("app-workspace-browser")

    demo.beat("find")
    demo.click(page.get_by_role("button", name="Find A Space"))
    demo.click(side.locator("button").filter(has=page.get_by_text("gamespace", exact=True)))
    with demo.hidden():
        demo.wait(side.get_by_text(NAME, exact=True))
    demo.hover(side.locator("input").first, dwell_s=1.0)
    demo.hover(side.get_by_text(NAME, exact=True), dwell_s=1.2)
    card = side.locator("app-gamespace-card").filter(has_text=NAME)
    demo.hover(card.get_by_text("Preview", exact=True), dwell_s=0.6)

    demo.beat("preview")
    with demo.hidden():
        # TopoMojo's presence bar reads "disconnected" on a preview (it joins a hub room only
        # once a gamespace exists): hide it on the preview page, show it again once the
        # gamespace runs ("connected"). Revision 3 rule 1: no failure-looking state on screen.
        page.evaluate(HIDE_PRESENCE_JS)
    demo.click(card.get_by_text("Preview", exact=True))
    with demo.hidden():
        demo.wait(page.get_by_role("button", name="Start"))
    demo.click(page.locator("button[aria-label='Toggle sidebar']"))
    demo.hover(page.get_by_role("heading", name=NAME), dwell_s=0.6)
    demo.hover(page.locator("table"), dwell_s=0.8)

    demo.beat("start")
    demo.click(page.get_by_role("button", name="Start"))
    demo.click(page.get_by_role("button", name="Confirm"), submits=True)
    if demo.dry_run:  # nothing started: the rest needs a running gamespace
        for b in ("resources", "evidence", "answer", "graded", "retry"):
            demo.beat(b)
        return
    with demo.hidden():
        demo.wait(page.get_by_text("Gamespace Resources", exact=True), timeout_s=60)
        demo.wait(page.locator("app-gamespace-quiz input").first, timeout_s=30)
        page.evaluate(SHOW_PRESENCE_JS)
    demo.hover(page.locator(".clock").first, dwell_s=0.8)

    demo.beat("resources")
    demo.scroll(to=page.get_by_role("button", name="hsm-hmi-02"))
    for name in ("analyst", "eng-ws-03", "hsm-hmi-02"):
        demo.hover(page.get_by_role("button", name=name, exact=True), dwell_s=0.5)

    v = which(page)
    quiz = page.locator("app-gamespace-quiz")
    demo.beat("evidence")
    code = quiz.locator("pre").first
    demo.scroll(to=quiz.locator(".form-group").nth(2))
    demo.hover(quiz.get_by_text("File audit excerpt from HSM-HMI-02", exact=True), dwell_s=1.0)
    # line by line (copy, start, rename) rather than one long still hover on the block
    demo.hover(code, dwell_s=0.4)
    box = code.bounding_box()
    if box:
        for frac in (0.3, 0.55, 0.8):
            demo.move((int(box["x"] + box["width"] * 0.35), int(box["y"] + box["height"] * frac)))
            demo.pause(0.7)

    demo.beat("answer")
    inputs = quiz.locator("input.form-control")
    demo.type(inputs.nth(0), v.file)
    demo.type(inputs.nth(1), v.source)
    demo.type(inputs.nth(2), topomojo.first_try(v))

    demo.beat("graded")
    demo.scroll(to=quiz.get_by_role("button", name="Submit"))
    demo.click(quiz.get_by_role("button", name="Submit"))
    demo.click(quiz.get_by_role("button", name="Confirm"), submits=True)
    with demo.hidden():
        demo.wait(quiz.get_by_text("70 of 100", exact=False))
    demo.scroll(quiz.get_by_role("button", name="Submit"), to=quiz.get_by_text("70 of 100", exact=False))
    demo.hover(quiz.locator(".form-group").nth(0).locator("label"), dwell_s=0.5)
    demo.hover(quiz.locator(".form-group").nth(2).locator("label"), dwell_s=0.7)
    demo.hover(quiz.get_by_text("70 of 100", exact=False), dwell_s=0.6)
    demo.hover(quiz.locator(".pop-warning", has_text=" of 3").last, dwell_s=0.6)

    demo.beat("retry")
    demo.type(inputs.nth(2), v.started, clear=True)
    demo.click(quiz.get_by_role("button", name="Submit"))
    demo.click(quiz.get_by_role("button", name="Confirm"), submits=True)
    # a visible wait: the page reflows (Game Over), and a hidden() span here would
    # crossfade the two layouts into a double exposure
    demo.wait(quiz.get_by_text("100 of 100", exact=False))
    with demo.keep():
        demo.hover(quiz.get_by_text("100 of 100", exact=False), dwell_s=1.2)
