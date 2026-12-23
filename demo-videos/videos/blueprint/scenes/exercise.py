"""blueprint / exercise: the Exercise View (the timeline facilitators follow during the
exercise), then the Info tab's Download menu (the MSEL as a json or xlsx file).

Reads only (the menu stays open at the end; nothing is downloaded). setup() re-runs the seed and
opens the Exercise View off camera."""

from demo_videos import seeding


def nav(page, name):
    return page.locator("mat-drawer mat-list-item").filter(has=page.get_by_text(name, exact=True))


def setup(demo, vars):
    seeding.module("blueprint").seed(seeding.app(vars["stack"], "blueprint", log=lambda m: None))
    page = demo.page
    page.reload(wait_until="load")
    nav(page, "Exercise View").click()
    demo.wait(page.get_by_text("Decide when to restart the line", exact=True), timeout_s=30)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def run(demo, vars):
    page = demo.page

    demo.beat("view")
    demo.hover(nav(page, "Exercise View"), dwell_s=0.5)
    demo.hover(page.get_by_text("Start Move 2 — Containment", exact=True), dwell_s=0.6)
    demo.hover(page.get_by_text("Operators report HSM-HMI-02 screens going black, one after another.", exact=True),
               dwell_s=0.9)
    demo.hover(page.get_by_text("Local news reports that the mill's hot strip line is down.", exact=True), dwell_s=0.8)
    demo.hover(page.get_by_text("The facilitator asks for a restart decision and a public statement.", exact=True),
               dwell_s=1.0)

    demo.beat("record")
    demo.click(nav(page, "Info"))
    download = page.locator('button[data-wt-title="Download"]')
    with demo.hidden():
        demo.wait(download)
    demo.click(download)
    item = page.get_by_role("menuitem").filter(has_text="xlsx")
    demo.wait(item)
    demo.hover(page.get_by_role("menuitem").filter(has_text="json"), dwell_s=0.8)
    with demo.keep():  # the take ends with the menu open (closing it would be the frame held)
        demo.hover(item, dwell_s=2.5)
