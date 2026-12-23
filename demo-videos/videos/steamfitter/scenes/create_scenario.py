"""steamfitter / create-scenario: the planner creates a scenario from the template "Brightwater
injects", finds it under Scenarios ("Select a view!": it has no Player view yet), and opens its
edit form to show the view and the start and end times, then cancels.

Creates a scenario on camera ("Brightwater injects - Exercise Planner": Steamfitter names it
after the user, and it isn't seeded), so setup() deletes the one an earlier take left, through
the seed helper. The planner sees no Player views (they aren't on the view's teams), so the
scene doesn't open the View list."""

from demo_videos import seeding

TEMPLATE = "Brightwater injects"
CREATED = "Brightwater injects - Exercise Planner"


def row(page, name):
    return page.get_by_role("row").filter(has=page.get_by_text(name, exact=True))


def setup(demo, vars):
    steamfitter = seeding.module("steamfitter")
    steamfitter.delete_scenario(seeding.app(vars["stack"], "steamfitter", log=lambda m: None), CREATED)
    page = demo.page
    page.reload(wait_until="load")
    page.get_by_text(TEMPLATE, exact=True).wait_for()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def run(demo, vars):
    page = demo.page

    demo.beat("create")
    demo.hover(page.get_by_text(TEMPLATE, exact=True), dwell_s=0.6)
    demo.click(page.locator(f'button[aria-label="Menu for {TEMPLATE}"]'))
    demo.click(page.get_by_role("menuitem", name="Create a Scenario"))
    dialog = page.get_by_role("dialog")
    demo.wait(dialog.get_by_text("Create Scenario", exact=True))
    demo.hover(dialog.get_by_text("Are you sure", exact=False), dwell_s=0.8)
    demo.click(dialog.get_by_role("button", name="Yes"), submits=True)
    if demo.dry_run:
        demo.key("Escape")

    demo.beat("list")
    demo.click(page.get_by_text("My Scenario Templates", exact=True))
    demo.click(page.get_by_text("Scenarios", exact=True))
    with demo.hidden():  # the scenario list loads
        demo.wait(page.get_by_text("My Scenarios", exact=True))
        if not demo.dry_run:
            demo.wait(row(page, CREATED).get_by_text("Select a view!", exact=True), timeout_s=20)
    if not demo.dry_run:
        demo.hover(page.get_by_text("My Scenarios", exact=True), dwell_s=0.6)
        demo.hover(row(page, CREATED).get_by_text(CREATED, exact=True), dwell_s=1.0)
        demo.hover(row(page, CREATED).get_by_text("Select a view!", exact=True), dwell_s=1.0)
        # rest on the row's menu button (the next beat opens it), off the text being read
        demo.hover(page.locator(f'button[aria-label="Menu for {CREATED}"]'), dwell_s=0.8)

    demo.beat("edit")
    if not demo.dry_run:
        demo.click(page.locator(f'button[aria-label="Menu for {CREATED}"]'))
        demo.click(page.get_by_role("menuitem", name="Edit"))
        dialog = page.get_by_role("dialog")
        demo.wait(dialog.get_by_text("Edit Scenario", exact=True))
        demo.hover(dialog.get_by_role("combobox").first, dwell_s=1.0)
        demo.hover(dialog.get_by_text("Start Date / Time (required)", exact=True), dwell_s=0.8)
        with demo.keep():
            demo.hover(dialog.get_by_text("End Date / Time (required)", exact=True), dwell_s=1.0)
        demo.click(dialog.get_by_role("button", name="Cancel"))
    else:
        demo.pause(1.0)
