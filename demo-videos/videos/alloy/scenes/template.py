"""alloy / template: the admin opens the seeded event template "Brightwater SOC practice
range" and walks through its three links (Player view, Caster directory, Steamfitter
scenario template), its duration and Public, then cancels. Read only.

The Player view field shows "Brightwater Exercise Template": Alloy's dialog names only Player
views saved as templates that the signed-in user is a member of, so the template links the
Player view template seed/player.py makes for Alloy, with the admin on its Admin team.

setup() deletes the template an earlier take of `new-template` cloned, so the list starts
with the seeded template alone."""

from demo_videos import seeding

TEMPLATE = "Brightwater SOC practice range"


def row(page, name):
    return page.get_by_role("row").filter(has=page.get_by_text(name, exact=True))


def field(dialog, label):
    return dialog.locator("mat-form-field").filter(has_text=label)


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

    demo.beat("open")
    demo.hover(row(page, TEMPLATE).get_by_text(TEMPLATE, exact=True), dwell_s=1.5)
    demo.click(row(page, TEMPLATE).locator("button").first)
    dialog = page.get_by_role("dialog")
    demo.wait(dialog.get_by_text("Edit Event Template", exact=True))
    with demo.hidden():  # the three lists fill the link fields
        page.wait_for_function(
            "() => [...document.querySelectorAll('mat-dialog-container input')]"
            ".some(i => i.value === 'Brightwater injects')", timeout=15000)
    demo.hover(field(dialog, "Name (required)").locator("input"), dwell_s=0.8)
    with demo.keep():
        demo.hover(field(dialog, "Event Template Description").locator("textarea"), dwell_s=2.5)

    demo.beat("view")
    demo.hover(field(dialog, "Player View Template").get_by_text("Player View Template"), dwell_s=1.0)
    with demo.keep():  # move between label and value: a still pointer reads as a freeze
        demo.hover(field(dialog, "Player View Template").locator("input"), dwell_s=1.8)
        demo.hover(field(dialog, "Player View Template").get_by_text("Player View Template"), dwell_s=0.7)
        demo.hover(field(dialog, "Player View Template").locator("input"), dwell_s=1.5)
    with demo.keep():  # not the copy button: it has a Material tooltip
        demo.hover(field(dialog, "Name (required)").locator("input"), dwell_s=0.3)
        demo.hover(field(dialog, "Player View Template").locator("input"), dwell_s=2.5)

    demo.beat("directory")
    demo.hover(field(dialog, "Caster Directory").get_by_text("Caster Directory"), dwell_s=1.0)
    with demo.keep():
        demo.hover(field(dialog, "Caster Directory").locator("input"), dwell_s=1.8)
        demo.hover(field(dialog, "Caster Directory").get_by_text("Caster Directory"), dwell_s=0.8)
        demo.hover(field(dialog, "Caster Directory").locator("input"), dwell_s=1.8)
        demo.hover(field(dialog, "Caster Directory").get_by_text("Caster Directory"), dwell_s=0.8)
        demo.hover(field(dialog, "Caster Directory").locator("input"), dwell_s=1.8)

    demo.beat("scenario")
    demo.hover(field(dialog, "Steamfitter Scenario Template").get_by_text("Steamfitter Scenario Template"), dwell_s=1.0)
    with demo.keep():
        demo.hover(field(dialog, "Steamfitter Scenario Template").locator("input"), dwell_s=1.8)
        demo.hover(field(dialog, "Steamfitter Scenario Template").get_by_text("Steamfitter Scenario Template"), dwell_s=0.8)
        demo.hover(field(dialog, "Steamfitter Scenario Template").locator("input"), dwell_s=1.8)

    demo.beat("publish")
    demo.hover(field(dialog, "Duration Hours").locator("input"), dwell_s=0.8)
    demo.hover(dialog.locator("mat-checkbox").filter(has_text="Public"), dwell_s=1.0)
    with demo.keep():
        demo.hover(dialog.get_by_role("button", name="Cancel"), dwell_s=0.8)
    demo.click(dialog.get_by_role("button", name="Cancel"))
