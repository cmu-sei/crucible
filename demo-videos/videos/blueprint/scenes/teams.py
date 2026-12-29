"""blueprint / teams: the Teams tab (the four teams and their CITE team types), then the
Organizations tab (the outside organizations injects come from).

Reads only. setup() re-runs the seed and opens the Teams tab off camera."""

from demo_videos import seeding


def nav(page, name):
    return page.locator("mat-drawer mat-list-item").filter(has=page.get_by_text(name, exact=True))


def setup(demo, vars):
    seeding.module("blueprint").seed(seeding.app(vars["stack"], "blueprint", log=lambda m: None))
    page = demo.page
    page.reload(wait_until="load")
    nav(page, "Teams").click()
    demo.wait(page.get_by_role("cell", name="Incident Command", exact=True), timeout_s=30)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def run(demo, vars):
    page = demo.page

    demo.beat("teams")
    demo.hover(nav(page, "Teams"), dwell_s=0.4)
    # "SOC" is both the short name and the name: the second cell is the name
    demo.hover(page.get_by_role("cell", name="SOC", exact=True).last, dwell_s=0.5)
    for name in ("Plant OT", "Incident Command"):
        demo.hover(page.get_by_role("cell", name=name, exact=True), dwell_s=0.5)
    demo.hover(page.get_by_role("cell", name="Exercise Control", exact=True), dwell_s=0.7)

    demo.beat("type")
    # not the Team Type header: it has a tooltip
    demo.hover(page.get_by_role("row").filter(has_text="SOC").get_by_text("Response team", exact=True), dwell_s=0.6)
    demo.hover(page.get_by_role("row").filter(has_text="Plant OT").get_by_text("Response team", exact=True), dwell_s=0.8)
    demo.hover(page.get_by_role("row").filter(has_text="Exercise Control").get_by_text("Exercise control", exact=True),
               dwell_s=0.6)

    demo.beat("orgs")
    demo.click(nav(page, "Organizations"))
    with demo.hidden():
        demo.wait(page.get_by_role("cell", name="Riverbend Daily News", exact=True))
    for name in ("Brightwater Head Office", "Furnace Hill Automation", "Riverbend Daily News"):
        demo.hover(page.get_by_role("cell", name=name, exact=True), dwell_s=0.6)
    with demo.keep():
        demo.hover(page.get_by_role("cell", name="Ridgeline Mutual Insurance", exact=True), dwell_s=0.6)
        demo.hover(page.get_by_role("row").filter(has_text="Ridgeline").get_by_text("RMI", exact=True), dwell_s=1.0)
