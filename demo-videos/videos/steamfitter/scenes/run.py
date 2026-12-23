"""steamfitter / run: the facilitator starts the scenario "Brightwater injects - exercise
day", looks over the scheduled task tree, and opens the manual task's menu.

Starting changes the scenario (status active), so setup() puts it back: the seed helper
deletes it and creates it again from the template, ready and with no results.
The scene ends while the tasks are still scheduled: the first time-triggered task waits five
minutes (seed/steamfitter.py), so no task has run and no result is on camera (Revision 3,
rule 1). The scene never opens a task's details or results.

Steamfitter UI 3.12.0 redraws the task tree empty after a start (the live updates replace
the rows); a reload shows it again, inside a hidden span."""

from demo_videos import seeding

SCENARIO = "Brightwater injects - exercise day"
INVOICE = "Open the invoice attachment on OFF-WS-12"
NOTE = "Drop ransom note on HSM-HMI-02"
RETRY = "Open the attachment on ENG-WS-04"
POWER = "Power off HSM-HMI-02"
BLANK = "Blank the HMI screens"


def task(page, name):
    return page.locator("mat-expansion-panel-header", has=page.get_by_text(name, exact=True))


def row(page):
    return page.get_by_role("row").filter(has=page.get_by_text(SCENARIO, exact=True))


def setup(demo, vars):
    steamfitter = seeding.module("steamfitter")
    steamfitter.reset_scenario(seeding.app(vars["stack"], "steamfitter", log=lambda m: None))
    page = demo.page
    # Steamfitter caches a user's claims for 60 s, so the new scenario can take up to a
    # minute to appear in the facilitator's list
    ready = row(page).get_by_text("ready", exact=True)
    for _ in range(12):
        page.reload(wait_until="load")
        try:
            ready.wait_for(timeout=10000)
            break
        except Exception:  # noqa: BLE001 - not listed yet
            continue
    ready.wait_for(timeout=10000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def open_tree(demo, page):
    """Unfold the scenario's tasks, if the row isn't open yet."""
    if not task(page, POWER).is_visible():
        page.get_by_text(SCENARIO, exact=True).click()
    task(page, POWER).wait_for()


def run(demo, vars):
    page = demo.page

    demo.beat("scenario")
    demo.hover(page.get_by_text(SCENARIO, exact=True), dwell_s=0.6)
    demo.click(page.get_by_text(SCENARIO, exact=True))
    with demo.hidden():
        demo.wait(task(page, POWER))
    demo.hover(task(page, INVOICE).get_by_text(INVOICE, exact=True), dwell_s=0.6)
    demo.hover(row(page).get_by_text("Brightwater Ransomware Exercise", exact=True), dwell_s=1.2)
    demo.hover(row(page).get_by_text("ready", exact=True), dwell_s=1.0)

    demo.beat("start")
    demo.click(page.locator(f'button[aria-label="Menu for {SCENARIO}"]'))
    demo.click(page.get_by_role("menuitem", name="Start"))
    dialog = page.get_by_role("dialog")
    demo.wait(dialog.get_by_text("Start Scenario", exact=True))
    demo.click(dialog.get_by_role("button", name="Yes"), submits=True)
    if not demo.dry_run:
        with demo.hidden():  # the live updates empty the tree; reload it (see the docstring)
            row(page).get_by_text("active", exact=True).wait_for(timeout=30000)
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
    demo.hover(task(page, RETRY).locator("mat-icon").nth(1), dwell_s=0.8)

    demo.beat("manual")
    demo.hover(task(page, POWER).locator("mat-icon").nth(1), dwell_s=0.5)
    demo.click(page.locator(f'button[aria-label="Menu for {POWER}"]'))
    demo.wait(page.get_by_role("menuitem", name="Edit"))
    with demo.keep():
        # Execute is offered only while the scenario is active (not in a dry run)
        demo.hover(page.get_by_role("menuitem", name="Execute" if not demo.dry_run else "Edit"), dwell_s=1.5)
    demo.key("Escape")
