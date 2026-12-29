"""blueprint / push: on the Info tab the planner checks the apps to set up (Player, Gallery,
CITE), presses Push Integrations and confirms. Blueprint shows its progress card while it
builds them (about 10 s: the first seconds are on camera, the rest is cut), then the Info tab
again, now listing the new Player view, Gallery collection and exhibit, and CITE evaluation.

The push creates objects named after the MSEL ("Brightwater Ransomware"), never the seeded
ones the other videos use. setup() re-runs the seed, whose pull() removes an earlier take's
push first (seed/blueprint.py), so every take pushes from the same state; the next Blueprint
scene's setup removes this one.

The Info tab lists in-cluster URLs (Exercise View, Starter, Assessor) just below the
integration settings. The scroll is measured so the settings' heading lands at HEADING_Y,
which keeps those URLs below the fold, and the take fails if one is in view. The pointer
never rests on the pushed objects' "open" icons: Chromium's status bubble would show the
link's address."""

import re

from demo_videos import seeding
from demo_videos.scene_api import TakeFailed

#: Where the "Applications to Integrate" heading should end up (CSS px from the top).
HEADING_Y = 330
#: ... and after the push, higher, so all the new objects' rows fit above the in-cluster URLs.
DONE_Y = 262
PUSHED = "Brightwater Ransomware"

SCROLL_JS = """(e, y) => {
  let p = e.parentElement;
  while (p && !(p.scrollHeight > p.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(p).overflowY)))
    p = p.parentElement;
  (p || document.scrollingElement).scrollBy(0, e.getBoundingClientRect().top - y);
}"""


def scroll_to(locator, y):
    """Off camera: scroll the element's scroll container so the element's top lands at y."""
    locator.evaluate(SCROLL_JS, y)


def nav(page, name):
    return page.locator("mat-drawer mat-list-item").filter(has=page.get_by_text(name, exact=True))


def setup(demo, vars):
    seeding.module("blueprint").seed(seeding.app(vars["stack"], "blueprint", log=lambda m: None))
    page = demo.page
    page.reload(wait_until="load")
    nav(page, "Info").click()
    demo.wait(page.locator("b", has_text="Applications to Integrate").first, timeout_s=30)
    demo.wait(page.locator('button[data-wt-title="Push Integrations"]'), timeout_s=30)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


URLS_IN_VIEW_JS = """() => [...document.querySelectorAll('a, span, div')].filter(e => e.children.length === 0 &&
    /svc\\.cluster\\.local|https?:\\/\\//.test(e.textContent))
  .some(e => { const r = e.getBoundingClientRect(); return r.height > 0 && r.top < window.innerHeight && r.bottom > 0; })"""


def check_urls(page):
    if page.evaluate(URLS_IN_VIEW_JS):
        raise TakeFailed("an in-cluster URL is on screen on the Info tab")


def run(demo, vars):
    page = demo.page
    heading = page.locator("b", has_text="Applications to Integrate").first

    demo.beat("settings")
    demo.hover(nav(page, "Info"), dwell_s=0.4)
    top = heading.evaluate("e => e.getBoundingClientRect().top")
    demo.scroll(page.get_by_text("Card Image", exact=True), by=int(top - HEADING_Y))
    check_urls(page)
    for name in ("Player", "Gallery", "CITE"):
        demo.hover(page.locator("mat-checkbox").filter(has_text=name).first, dwell_s=0.6)

    demo.beat("push")
    demo.click(page.locator('button[data-wt-title="Push Integrations"]'))
    dialog = page.get_by_role("dialog")
    with demo.hidden():
        # Blueprint's confirmation warns that a Gallery inject "is missing required fields"
        # whenever the MSEL has Gallery injects: its check reads the events' data values from
        # a list that never holds them (blueprint-ui 1.12.0), although every field is filled
        # (seed/blueprint.py values()). The false warning stays off camera.
        demo.wait(dialog.get_by_text(re.compile("push MSEL data")))
        demo.click(dialog.get_by_role("button", name=re.compile(r"^\s*(Yes|OK|Confirm|Continue)\s*$", re.I)),
                   submits=True)
        demo.wait(page.locator(".status-message"))
    demo.hover(page.locator(".status-message"), dwell_s=0.8)  # the push takes 3-10 s
    with demo.hidden():  # the push takes about 10 s; Blueprint then shows the Info tab again
        demo.wait(page.locator('button[data-wt-title="Remove Integrations"]'), timeout_s=180)
        demo.wait(lambda: page.locator(".integration-name", has_text=PUSHED).count() >= 3, timeout_s=60)
        if page.get_by_text("Integration Failed", exact=False).count():
            raise TakeFailed("the push failed")
        # After the push Blueprint redraws the Info tab at its top, and its "Set a Start Time"
        # box shows unchecked until the page is loaded again (the MSEL keeps its start time):
        # reload, then scroll to the integration settings, all off camera.
        page.reload(wait_until="load")
        nav(page, "Info").click()
        page.locator('button[data-wt-title="Remove Integrations"]').wait_for(timeout=60000)
        demo.wait(lambda: page.locator(".integration-name", has_text=PUSHED).count() >= 3, timeout_s=60)
        page.get_by_text("16 Mar 2027 08:00 UTC", exact=False).first.wait_for(timeout=30000)
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(1500)
        for _ in range(3):
            scroll_to(heading, DONE_Y)
            page.wait_for_timeout(800)
            if abs(heading.evaluate("e => e.getBoundingClientRect().top") - DONE_Y) <= 4:
                break
        else:
            raise TakeFailed("couldn't scroll the integration settings into place")
        check_urls(page)
        page.wait_for_timeout(700)

    demo.beat("done")
    names = page.locator(".integration-name", has_text=PUSHED)
    for i in range(names.count()):
        demo.hover(names.nth(i), dwell_s=0.9)
    check_urls(page)
    with demo.keep():
        demo.hover(heading, dwell_s=1.5)
    check_urls(page)
