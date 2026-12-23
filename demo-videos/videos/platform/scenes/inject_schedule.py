"""platform / steamfitter-run: the facilitator unfolds the scenario "Brightwater injects -
exercise day", starts it, and looks over the scheduled task tree (the Steamfitter video's
run.py, whose setup() and helpers this script loads from that file; REUSES puts it in this
video's content hash). The manual task's menu isn't opened.

That scene's `scenario` beat has about 5 s of footage, which left this video's 12 s of
narration on a frozen still (QA V6): here the pointer also walks the top-level tasks and the
scenario's start and end times. The `start` and `scheduled` beats are that scene's."""

import importlib.util
from pathlib import Path

REUSES = ["steamfitter/scenes/run.py"]

_spec = importlib.util.spec_from_file_location(
    "steamfitter_run", Path(__file__).resolve().parents[2] / "steamfitter" / "scenes" / "run.py")
_src = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_src)
setup, task, row, open_tree = _src.setup, _src.task, _src.row, _src.open_tree
SCENARIO, INVOICE, NOTE, RETRY, POWER, BLANK = (_src.SCENARIO, _src.INVOICE, _src.NOTE, _src.RETRY, _src.POWER,
                                                _src.BLANK)


def run(demo, vars):
    page = demo.page

    demo.beat("scenario")
    demo.hover(page.get_by_text(SCENARIO, exact=True), dwell_s=1.0)
    demo.click(page.get_by_text(SCENARIO, exact=True))
    with demo.hidden():
        demo.wait(task(page, POWER))
    for name in (BLANK, INVOICE, POWER):
        demo.hover(task(page, name).get_by_text(name, exact=True), dwell_s=1.0)
    demo.hover(row(page).get_by_text("Brightwater Ransomware Exercise", exact=True), dwell_s=1.2)
    demo.hover(row(page).get_by_role("cell").nth(-2), dwell_s=1.0)
    demo.hover(row(page).get_by_role("cell").last, dwell_s=1.0)
    demo.hover(row(page).get_by_text("ready", exact=True), dwell_s=1.2)

    demo.beat("start")
    demo.click(page.locator(f'button[aria-label="Menu for {SCENARIO}"]'))
    demo.click(page.get_by_role("menuitem", name="Start"))
    dialog = page.get_by_role("dialog")
    demo.wait(dialog.get_by_text("Start Scenario", exact=True))
    demo.click(dialog.get_by_role("button", name="Yes"), submits=True)
    if not demo.dry_run:
        with demo.hidden():  # the live updates empty the tree; reload it (the run.py docstring)
            row(page).get_by_text("active", exact=True).wait_for(timeout=60000)
            page.wait_for_timeout(3000)
            page.reload(wait_until="load")
            row(page).get_by_text("active", exact=True).wait_for(timeout=30000)
            open_tree(demo, page)
            page.wait_for_load_state("networkidle")
        demo.hover(row(page).get_by_text("active", exact=True), dwell_s=0.8)
    else:
        demo.key("Escape")

    demo.beat("scheduled")
    demo.hover(task(page, INVOICE).locator("mat-icon").nth(1), dwell_s=0.8)
    demo.hover(task(page, INVOICE).get_by_text(INVOICE, exact=True), dwell_s=0.6)
    demo.hover(task(page, BLANK).locator("mat-icon").nth(1), dwell_s=0.8)
    demo.click(page.locator(f'button[aria-label="toggle {INVOICE}"]'))
    demo.wait(task(page, NOTE))
    demo.hover(task(page, NOTE).locator("mat-icon").nth(1), dwell_s=0.6)
    with demo.keep():
        demo.hover(task(page, RETRY).locator("mat-icon").nth(1), dwell_s=0.8)
