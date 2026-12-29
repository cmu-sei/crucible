"""blueprint / msel: the planner reads the MSEL's Info tab (name, description, start time,
duration), then its Contributors: the unit "ARCRT Exercise Cell" and its members' roles.

Reads only. setup() re-runs the Blueprint seed (another take may have changed an inject or
left a tab open) and opens the Info tab off camera (Blueprint remembers the last tab)."""

from demo_videos import seeding

MSEL = "Brightwater Ransomware"
UNIT = "ARCRT Exercise Cell"


def nav(page, name):
    """A tab in the MSEL's left-hand navigation."""
    return page.locator("mat-drawer mat-list-item").filter(has=page.get_by_text(name, exact=True))


def field(page, label):
    """A form field on the Info tab, by its label."""
    return page.locator("mat-form-field").filter(has=page.locator("mat-label", has_text=label)).first


def setup(demo, vars):
    blueprint = seeding.module("blueprint")
    blueprint.seed(seeding.app(vars["stack"], "blueprint", log=lambda m: None))
    page = demo.page
    page.reload(wait_until="load")
    nav(page, "Info").click()
    demo.wait(field(page, "Start Date / Time"), timeout_s=30)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def run(demo, vars):
    page = demo.page

    demo.beat("open")
    demo.hover(nav(page, "Info"), dwell_s=0.8)
    demo.hover(page.get_by_text("Config", exact=True), dwell_s=0.6)
    demo.hover(field(page, "Name"), dwell_s=1.4)
    demo.hover(field(page, "Description"), dwell_s=1.8)
    demo.hover(page.get_by_text("159 / 600 characters"), dwell_s=0.8)

    demo.beat("schedule")
    demo.hover(field(page, "Start Date / Time"), dwell_s=0.8)
    demo.hover(field(page, "End Date / Time"), dwell_s=0.5)
    demo.hover(page.get_by_text("duration", exact=True), dwell_s=0.8)

    demo.beat("contributors")
    demo.click(nav(page, "Contributors"))
    row = page.get_by_role("row").filter(has_text=UNIT)
    with demo.hidden():  # the unit list loads after the tab opens
        demo.wait(row)
    demo.hover(page.get_by_role("columnheader", name="Short Name"), dwell_s=0.6)
    demo.hover(row.get_by_text("ARCRT", exact=True), dwell_s=1.0)
    demo.click(row.get_by_text(UNIT, exact=True))
    demo.wait(page.get_by_text("Exercise Facilitator", exact=True))
    demo.hover(page.get_by_text("Exercise Planner", exact=True).last, dwell_s=0.8)
    demo.hover(page.get_by_text("Exercise Facilitator", exact=True).last, dwell_s=0.8)

    demo.beat("roles")
    def person(name):  # one member's row in the unit: their name and role pickers
        return page.locator(".unit-detail").filter(has=page.get_by_text(name, exact=True))

    def picker(name, label):
        return person(name).locator("mat-form-field").filter(has=page.locator("mat-label", has_text=label))

    demo.hover(picker("Exercise Planner", "MSEL Roles"), dwell_s=1.2)
    with demo.keep():
        demo.hover(picker("Exercise Facilitator", "MSEL Roles"), dwell_s=1.4)
        demo.hover(picker("Exercise Facilitator", "CITE Role"), dwell_s=0.8)
