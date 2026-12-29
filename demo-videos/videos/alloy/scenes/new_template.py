"""alloy / new-template: the plant team's version of the exercise. The admin clones
"Brightwater SOC practice range" (Alloy saves the copy at once as "... - clone", not
public), opens the copy, renames it "Brightwater OT practice range", gives it its own
description, cuts the duration from 4 to 2 hours, swaps the Steamfitter scenario template
for "Brightwater plant OT injects" (the control-room injects, seed/steamfitter.py), ticks
Public and saves it. The Player view template and the Caster directory stay.

Creates a template on camera, so setup() deletes the copies an earlier take left (both
names) through the seed helper; a full seed run deletes them too."""

from demo_videos import seeding

TEMPLATE = "Brightwater SOC practice range"
CLONE = TEMPLATE + " - clone"
NEW_NAME = "Brightwater OT practice range"
#: The copy's own description (the clone keeps the SOC one). Under about 80 characters:
#: Alloy's list cuts longer ones (seed/alloy.py CAMERA_TEMPLATE_DESCRIPTION).
NEW_DESCRIPTION = "A shorter, control-room version of the exercise for the Plant OT team."
NEW_HOURS = "2"
SCENARIO = "Brightwater injects"
OT_SCENARIO = "Brightwater plant OT injects"


def row(page, name):
    return page.get_by_role("row").filter(has=page.get_by_text(name, exact=True))


def field(dialog, label):
    return dialog.locator("mat-form-field").filter(has_text=label)


def name_input(dialog):
    return field(dialog, "Name (required)").locator("input")


def links_loaded(page, scenario=SCENARIO):
    """Wait (hidden) until the dialog's link fields show their names."""
    page.wait_for_function(
        "(name) => [...document.querySelectorAll('mat-dialog-container input')].some(i => i.value === name)",
        arg=scenario, timeout=15000)


def setup(demo, vars):
    alloy = seeding.module("alloy")
    alloy.delete_camera_template(seeding.app(vars["stack"], "alloy", log=lambda m: None))
    page = demo.page
    page.reload(wait_until="load")
    row(page, TEMPLATE).wait_for(timeout=30000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def run(demo, vars):
    page = demo.page

    demo.beat("clone")
    demo.click(row(page, TEMPLATE).locator("button").first)
    dialog = page.get_by_role("dialog")
    demo.wait(dialog.get_by_text("Edit Event Template", exact=True))
    with demo.hidden():
        links_loaded(page)
    demo.hover(field(dialog, "Player View Template").locator("input"), dwell_s=0.6)
    demo.hover(field(dialog, "Steamfitter Scenario Template").locator("input"), dwell_s=0.6)
    demo.click(dialog.get_by_role("button", name="Clone"), submits=True)
    live = not demo.dry_run  # a dry run clones nothing: the later beats use the seeded row
    if live:
        with demo.hidden():
            demo.wait(row(page, CLONE), timeout_s=20)
        demo.hover(row(page, CLONE).get_by_text(CLONE, exact=True), dwell_s=1.5)
    else:
        demo.click(dialog.get_by_role("button", name="Cancel"))

    demo.beat("rename")
    if live:
        demo.click(row(page, CLONE).locator("button").first)
        demo.wait(dialog.get_by_text("Edit Event Template", exact=True))
        with demo.hidden():
            links_loaded(page)
        demo.type(name_input(dialog), NEW_NAME, clear=True)
        demo.type(field(dialog, "Event Template Description").locator("textarea"), NEW_DESCRIPTION, clear=True)

    demo.beat("changes")
    if live:
        hours = field(dialog, "Duration Hours").locator("input")
        demo.type(hours, NEW_HOURS, clear=True)
        demo.wait(lambda: hours.input_value() == NEW_HOURS, timeout_s=3)
        scenario = field(dialog, "Steamfitter Scenario Template").locator("input")
        demo.scroll(dialog.get_by_text("Player View Template", exact=True), to=scenario)
        demo.click(scenario)
        option = page.get_by_role("option", name=OT_SCENARIO, exact=True)
        demo.wait(option, timeout_s=10)
        demo.hover(page.get_by_role("option", name=SCENARIO, exact=True), dwell_s=0.5)
        demo.click(option)
        with demo.hidden():
            links_loaded(page, OT_SCENARIO)
        demo.hover(scenario, dwell_s=1.0)

    demo.beat("public")
    if live:
        public = dialog.locator("mat-checkbox").filter(has_text="Public")
        demo.scroll(dialog.get_by_text("Steamfitter Scenario Template", exact=True), to=public)
        demo.hover(public, dwell_s=0.6)
        demo.click(public.locator("input"))
        demo.wait(lambda: public.locator("input").is_checked(), timeout_s=3)
        demo.hover(dialog.get_by_role("button", name="Save"), dwell_s=0.5)
        demo.click(dialog.get_by_role("button", name="Save"), submits=True)
        with demo.hidden():
            demo.wait(dialog, state="hidden", timeout_s=20)
            demo.wait(row(page, NEW_NAME), timeout_s=20)

    demo.beat("saved")
    if live:
        demo.hover(row(page, NEW_NAME).get_by_text(NEW_NAME, exact=True), dwell_s=1.5)
    with demo.keep():
        if live:
            demo.hover(row(page, NEW_NAME).get_by_text(NEW_DESCRIPTION, exact=True), dwell_s=1.2)
        demo.hover(row(page, TEMPLATE).get_by_text(TEMPLATE, exact=True), dwell_s=1.2)
        demo.hover(row(page, TEMPLATE).locator("td").nth(3), dwell_s=1.0)
