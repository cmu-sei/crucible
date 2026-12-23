"""alloy / event: the admin's Events list shows SOC Analyst 1's active event (owner, status,
expiration). Then the row opens on its memberships. The event's edit dialog isn't opened:
it is a column of raw ids (user, template, view, workspace, run, scenario), and the launch
scene already shows the result by name (Open Event lands in the copied Player view).

Reads only, but needs an active event: the launch scene leaves one. Run alone, setup()
launches one as soc-1 through the API (about 12 s)."""

from demo_videos import seeding

EVENT = "Brightwater SOC practice range - SOC Analyst 1"


def row(page):
    return page.get_by_role("row").filter(has=page.get_by_text(EVENT, exact=True))


def setup(demo, vars):
    alloy = seeding.module("alloy")
    s = seeding.app(vars["stack"], "alloy", log=lambda m: None)
    alloy.active_event(vars["stack"], s, "soc-1")
    page = demo.page
    page.reload(wait_until="load")
    row(page).first.wait_for(timeout=30000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def run(demo, vars):
    page = demo.page
    r = row(page).first

    demo.beat("list")
    demo.hover(r.get_by_text(EVENT, exact=True), dwell_s=0.8)
    demo.hover(r.get_by_text("SOC Analyst 1", exact=True), dwell_s=0.7)
    demo.hover(r.get_by_text("Active", exact=True), dwell_s=0.7)
    demo.hover(r.locator("td").last, dwell_s=0.8)

    demo.beat("members")
    demo.click(r.get_by_text(EVENT, exact=True))
    members = page.get_by_text("Event Members", exact=True)
    demo.wait(members)
    demo.hover(page.get_by_text("Users/Groups", exact=True), dwell_s=0.8)
    demo.hover(members, dwell_s=0.8)
    demo.hover(page.get_by_text("Manager", exact=True).first, dwell_s=1.0)
