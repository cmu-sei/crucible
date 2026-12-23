"""platform / blueprint-push: on the Info tab the planner shows the apps to set up (Player,
Gallery, CITE), presses Push Integrations and confirms, and Blueprint's progress card runs;
the take ends on the plan, the Scenario Events tab (the Blueprint video's push.py, whose
setup() and helpers this script loads from that file; REUSES puts it in this video's content
hash).

That scene shows the card for under a second and then the Info tab with the pushed objects,
which this video leaves out (the platform design keeps the shorter pushed name "Brightwater
Ransomware" off camera); its cut left the 9 s `push` narration on a frozen still (QA V6). The
push takes 3-10 s, and the card closes when it ends, onto an Info tab that lists the pushed
objects. So the pointer stays on the card for at most 4 s, the end of the push is off camera,
and the beat ends on the MSEL's injects, under "Nobody types the plan in twice"."""

import importlib.util
import re
from pathlib import Path

REUSES = ["blueprint/scenes/push.py"]

_spec = importlib.util.spec_from_file_location(
    "blueprint_push", Path(__file__).resolve().parents[2] / "blueprint" / "scenes" / "push.py")
_src = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_src)
setup, nav, check_urls, HEADING_Y = _src.setup, _src.nav, _src.check_urls, _src.HEADING_Y
TakeFailed = _src.TakeFailed

PROGRESS_MAX_S = 4.0
MOVE_1 = "Start Move 1 — Detection"
MOVE_3 = "Start Move 3 — Recovery"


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
    push = page.locator('button[data-wt-title="Push Integrations"]')
    demo.hover(push, dwell_s=1.0)
    demo.click(push)
    dialog = page.get_by_role("dialog")
    with demo.hidden():
        # Blueprint's confirmation shows a false "missing required fields" warning for Gallery
        # injects (blueprint-ui 1.12.0; the push.py comment): it stays off camera
        demo.wait(dialog.get_by_text(re.compile("push MSEL data")))
        demo.click(dialog.get_by_role("button", name=re.compile(r"^\s*(Yes|OK|Confirm|Continue)\s*$", re.I)),
                   submits=True)
        demo.wait(page.locator(".status-message"))
    card = page.get_by_text("Processing integrations", exact=False)
    demo.hover(page.locator(".status-message"), dwell_s=1.0)
    with demo.keep():  # the card's progress runs under the pointer, while it lasts
        waited = 0.0
        while waited < PROGRESS_MAX_S and card.is_visible():
            demo.pause(0.1)
            waited += 0.1
    with demo.hidden():  # the push ends (3-10 s); its Info tab lists the pushed names: off camera
        demo.wait(page.locator('button[data-wt-title="Remove Integrations"]'), timeout_s=180)
        if page.get_by_text("Integration Failed", exact=False).count():
            raise TakeFailed("the push failed")
        nav(page, "Scenario Events").click()
        demo.wait(page.get_by_text(MOVE_1, exact=True), timeout_s=30)
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(800)
    # the plan, written once
    demo.hover(page.get_by_text(MOVE_1, exact=True), dwell_s=1.0)
    with demo.keep():
        demo.hover(page.get_by_text(MOVE_3, exact=True), dwell_s=1.2)
