"""steamfitter / new-task: the planner adds a follow-on task under the ransom note: run a
command that stops the backup service, triggered on success, on every VM whose name
contains WS (the workstations).

Creates data on camera, so setup() deletes the task left by an earlier take (through the
seed helper; the name is not in the seed), then opens the template and unfolds the invoice
task off camera."""

from demo_videos import seeding

TEMPLATE = "Brightwater injects"
INVOICE = "Open the invoice attachment on OFF-WS-12"
NOTE = "Drop ransom note on HSM-HMI-02"
NAME = "Stop backups on every workstation"
ACTION = "Run a command on the guest VM (and capture output)"
COMMAND = "sc.exe"
ARGS = "stop BackupAgent"
MASK = "WS"


def task(page, name):
    return page.locator("mat-expansion-panel-header", has=page.get_by_text(name, exact=True))


def setup(demo, vars):
    steamfitter = seeding.module("steamfitter")
    steamfitter.delete_task(seeding.app(vars["stack"], "steamfitter", log=lambda m: None), NAME)
    page = demo.page
    page.reload(wait_until="load")
    page.get_by_text(TEMPLATE, exact=True).click()
    task(page, INVOICE).wait_for()
    page.locator(f'button[aria-label="toggle {INVOICE}"]').click()
    task(page, NOTE).wait_for()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def run(demo, vars):
    page = demo.page

    demo.beat("add")
    demo.hover(task(page, NOTE).get_by_text(NOTE, exact=True), dwell_s=0.5)
    demo.click(page.locator(f'button[aria-label="Menu for {NOTE}"]'))
    demo.click(page.get_by_role("menuitem", name="New"))
    dialog = page.get_by_role("dialog")
    demo.wait(dialog.get_by_text("Add Task", exact=True))
    demo.type(dialog.get_by_role("textbox", name="Name"), NAME)

    demo.beat("action")
    demo.click(dialog.get_by_role("combobox", name="Select an Action"))
    demo.click(page.get_by_role("option").filter(has_text=ACTION))
    demo.hover(dialog.get_by_role("textbox", name="Username").first, dwell_s=0.6)
    demo.type(dialog.get_by_role("textbox", name="Command"), COMMAND)
    demo.type(dialog.get_by_role("textbox", name="Arguments"), ARGS)

    demo.beat("trigger")
    trigger = dialog.get_by_role("combobox", name="Trigger Condition")
    demo.scroll(dialog.get_by_text("Working Directory"), by=300)
    demo.click(trigger)
    demo.click(page.get_by_role("option", name="Success", exact=True))

    demo.beat("mask")
    mask = dialog.get_by_role("textbox", name="VM Mask (VM name includes this text)")
    demo.scroll(dialog.get_by_text("Scoring", exact=True), by=1400)
    demo.type(mask, MASK)
    demo.hover(dialog.get_by_text("VM Selection", exact=True), dwell_s=0.8)
    demo.click(dialog.get_by_role("button", name="Save"), submits=True)

    demo.beat("result")
    if not demo.dry_run:
        # the tree reloads with the ransom note folded; unfold it to show the new task
        toggle = page.locator(f'button[aria-label="toggle {NOTE}"]')
        with demo.hidden():
            demo.wait(toggle)
        demo.click(toggle)
        demo.wait(task(page, NAME))
        with demo.keep():
            demo.hover(task(page, NAME).get_by_text(NAME, exact=True), dwell_s=0.6)
            demo.hover(task(page, NAME).locator("mat-icon").nth(1), dwell_s=0.6)
            demo.hover(task(page, NOTE).get_by_text(NOTE, exact=True), dwell_s=1.2)
    else:
        demo.pause(1.0)
