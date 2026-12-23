"""blueprint / injects: the Scenario Events tab (the injects grouped by move, delta and real
times, senders, teams and delivery methods), one Gallery inject's article fields, and a
delivery method changed on camera: "Vendor offers clean HMI images" goes from Email to
Phone call, and is saved.

Changes seeded data, so setup() re-runs the Blueprint seed (which puts the delivery method
back to Email) and opens the Scenario Events tab off camera."""

from demo_videos import seeding

HMI = "HMI screens going dark on the hot strip mill"
VENDOR = "Vendor offers clean HMI images"


def nav(page, name):
    return page.locator("mat-drawer mat-list-item").filter(has=page.get_by_text(name, exact=True))


def row(page, name):
    return page.get_by_role("row").filter(has=page.get_by_text(name, exact=True))


def field(scope, label):
    # `has=` is relative to each form field, so it's built from the page, not the dialog
    return scope.locator("mat-form-field").filter(has=scope.page.locator("mat-label", has_text=label)).first


def setup(demo, vars):
    seeding.module("blueprint").seed(seeding.app(vars["stack"], "blueprint", log=lambda m: None))
    page = demo.page
    page.reload(wait_until="load")
    nav(page, "Info").click()
    page.wait_for_timeout(1000)
    nav(page, "Scenario Events").click()
    demo.wait(row(page, VENDOR).get_by_text("Email", exact=True), timeout_s=30)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def edit(demo, page, name):
    """Open an inject's Edit dialog through its row's action list."""
    demo.click(row(page, name).locator('button[data-wt-title$="Action List"]'))
    demo.click(page.get_by_role("menuitem", name="Edit"))
    dialog = page.get_by_role("dialog")
    demo.wait(dialog.get_by_text("Edit Event", exact=True))
    return dialog


def run(demo, vars):
    page = demo.page
    first = row(page, "Invoice email with an odd attachment")

    demo.beat("list")
    demo.hover(nav(page, "Scenario Events"), dwell_s=0.4)
    demo.hover(page.get_by_text("Start Move 1 — Detection", exact=True), dwell_s=0.6)
    demo.hover(first.get_by_text("+ 00:35:00"), dwell_s=0.5)
    demo.hover(first.get_by_text("BSW-HQ", exact=True), dwell_s=0.5)
    demo.hover(first.get_by_text("SOC", exact=True), dwell_s=0.6)

    demo.beat("clock")
    demo.click(page.locator('button[data-wt-title="Switch to Real Time"]'))
    with demo.hidden():
        demo.wait(lambda: "+ 00:35:00" not in first.inner_text())
    demo.hover(first.get_by_role("cell").nth(4), dwell_s=1.0)
    demo.hover(row(page, "Decide when to restart the line").get_by_role("cell").nth(4), dwell_s=1.0)

    demo.beat("delivery")
    demo.hover(page.get_by_role("columnheader").filter(has_text="Delivery"), dwell_s=0.8)
    demo.hover(first.get_by_text("Gallery", exact=True), dwell_s=0.9)
    demo.hover(row(page, HMI).get_by_text("Gallery", exact=True), dwell_s=0.7)
    demo.hover(row(page, "Line down at Brightwater Steel Works, crews sent home").get_by_text("Gallery", exact=True),
               dwell_s=0.8)
    demo.hover(row(page, "Leadership asks for a status update").get_by_text("Email", exact=True), dwell_s=0.5)
    demo.hover(row(page, "Engineering workstations stop responding").get_by_text("Phone call", exact=True), dwell_s=0.5)
    demo.hover(row(page, "Decide when to restart the line").get_by_text("In person", exact=True), dwell_s=0.6)

    demo.beat("open")
    demo.hover(page.get_by_text(HMI, exact=True), dwell_s=0.5)
    dialog = edit(demo, page, HMI)
    demo.hover(field(dialog, "Integration Target"), dwell_s=0.6)

    demo.beat("article")
    demo.click(dialog.get_by_role("tab", name="Gallery Article"))
    demo.wait(field(dialog, "Summary"))
    demo.hover(field(dialog, "Summary"), dwell_s=0.7)
    demo.hover(dialog.locator(".angular-editor-textarea"), dwell_s=0.7)
    demo.scroll(dialog.locator(".angular-editor-textarea"), by=600)
    demo.hover(field(dialog, "Card"), dwell_s=0.6)
    demo.hover(field(dialog, "Source Name"), dwell_s=0.6)
    demo.click(dialog.get_by_role("button", name="Cancel"))
    demo.wait(lambda: page.get_by_role("dialog").count() == 0)

    demo.beat("change")
    demo.hover(row(page, VENDOR).get_by_text(VENDOR, exact=True), dwell_s=0.5)
    dialog = edit(demo, page, VENDOR)
    demo.click(field(dialog, "Delivery Method"))
    demo.click(page.get_by_role("option", name="Phone call", exact=True))
    demo.click(dialog.get_by_role("button", name="Save"), submits=True)

    demo.beat("result")
    if not demo.dry_run:
        demo.wait(row(page, VENDOR).get_by_text("Phone call", exact=True))
        with demo.keep():
            demo.hover(row(page, VENDOR).get_by_text("Phone call", exact=True), dwell_s=0.6)
            demo.hover(row(page, VENDOR).get_by_text("FHA", exact=True), dwell_s=1.2)
    else:
        demo.click(dialog.get_by_role("button", name="Cancel"))
        demo.pause(1.0)
