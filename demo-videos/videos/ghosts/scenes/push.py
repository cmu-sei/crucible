"""ghosts / push: the planner opens "Engineering workday", sets the Ssh handler's UTC time
off to 23:00:00, saves, then applies the timeline to the Engineers group from the Machine
Groups page ("queued for 3 machine(s)").

GHOSTS opens that snackbar with a fixed `duration: 3500` (Ghosts.Frontend
machine-groups-list.component.ts, `notify`), which closed it mid-beat. Before the apply,
`hold_snackbar()` makes the page's 3500 ms timers last a minute, so the message stays up
until the scene ends (the next scene loads a new page, which undoes it).

Saves data: setup() puts the saved timelines back as seeded (seed.ghosts.reset_timelines).
Applying queues a machine update in GHOSTS for each of the group's machines; no client
ever collects it in the mocked stack, and nothing on camera shows the queue."""

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("ghosts_common", Path(__file__).with_name("_common.py"))
ui = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ui)


from demo_videos import seeding

TIMELINE = "Engineering workday"
LATE = "23:00:00"


def panel_header(page, handler):
    return page.locator("mat-expansion-panel-header").filter(has_text=f"{handler} · Step")


SNACKBAR_MS = 3500  # GHOSTS's notify() duration
HOLD_SNACKBAR_JS = """(ms) => {
  if (window.__demoVideosHold) return;
  window.__demoVideosHold = true;
  const orig = window.setTimeout;
  window.setTimeout = function (fn, delay, ...args) {
    return orig.call(this, fn, delay === ms ? 60000 : delay, ...args);
  };
}"""


def hold_snackbar(page):
    """Keep GHOSTS's "queued" snackbar up for the rest of the scene (see the docstring)."""
    page.evaluate(HOLD_SNACKBAR_JS, SNACKBAR_MS)


def setup(demo, vars):
    ghosts = seeding.module("ghosts")
    ghosts.reset_timelines(seeding.app(vars["stack"], "ghosts", log=lambda m: None))
    page = demo.page
    page.reload(wait_until="load")
    demo.wait(page.locator("tr.mat-mdc-row").filter(has_text=TIMELINE), timeout_s=30)
    ui.settle(page)


def run(demo, vars):
    page = demo.page
    row = page.locator("tr.mat-mdc-row").filter(has_text=TIMELINE)

    demo.beat("edit")
    demo.click(row.get_by_role("button", name="Timeline actions"))
    demo.click(ui.menu_item(page, "Edit"))
    with demo.hidden():
        demo.wait(panel_header(page, "Ssh"))
        page.wait_for_timeout(600)
    demo.click(panel_header(page, "BrowserChrome"))  # fold the first handler
    demo.wait(lambda: page.locator("mat-expansion-panel.mat-expanded").count() == 0)
    demo.click(panel_header(page, "Ssh"))
    ssh = page.locator("mat-expansion-panel").filter(has=panel_header(page, "Ssh"))
    off = ssh.locator("input[formcontrolname=utcTimeOff]")
    demo.wait(off)
    demo.scroll(to=off)
    demo.hover(ssh.locator("input[formcontrolname=utcTimeOn]"), dwell_s=0.5)
    demo.type(off, LATE, clear=True)
    demo.hover(panel_header(page, "Ssh").get_by_text(LATE, exact=False), dwell_s=0.8)

    demo.beat("save")
    save = page.get_by_role("button", name="Save changes")
    demo.scroll(to=save)
    demo.click(save, submits=True)
    with demo.hidden():  # back to the list
        if not demo.dry_run:
            demo.wait(page.locator("tr.mat-mdc-row").filter(has_text=TIMELINE))
        page.wait_for_timeout(500)

    demo.beat("apply")
    nav = page.get_by_role("button", name="Timelines menu")
    demo.scroll(to=nav)  # a no-op after the save went back to the list (dry runs stay put)
    demo.click(nav)
    demo.click(ui.menu_item(page, "Machine Groups"))
    with demo.hidden():
        demo.wait(ui.row(page, "Engineers"))
        page.wait_for_timeout(500)
    demo.click(ui.row(page, "Engineers").get_by_role("button", name="Group actions"))
    hold_snackbar(page)
    demo.click(ui.menu_item(page, "Apply Timeline"))
    dlg = ui.dialog(page)
    with demo.hidden():
        demo.wait(dlg.get_by_text(TIMELINE, exact=True))
    demo.click(dlg.get_by_role("option").filter(has_text=TIMELINE))
    demo.click(dlg.get_by_role("button", name="Run Timeline"), submits=True)

    demo.beat("queued")
    if not demo.dry_run:
        bar = page.locator("mat-snack-bar-container")
        demo.wait(bar)
        with demo.keep():
            demo.hover(bar, dwell_s=2.0)
            # the snackbar stays up (hold_snackbar): end on the group's machine count, with
            # the message still in view below
            demo.hover(ui.row(page, "Engineers").get_by_role("cell", name="3", exact=True), dwell_s=2.0)
            demo.wait(bar)  # still there at the end of the beat
