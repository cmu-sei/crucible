"""player / exercise: the admin opens the seeded view "Brightwater Ransomware Exercise": its
four applications, its teams, and which applications SOC and Incident Command get, and the
roles of the response teams and Exercise Control.

Reads only (it expands panels, which Player doesn't save). setup() deletes the view a take
of `create` leaves, so the views list shows only the seeded view."""

import re

from demo_videos import seeding

VIEW = "Brightwater Ransomware Exercise"
APPS = ("Gallery", "CITE", "Virtual Machines", "SOC Runbook")


def step(page, name):
    return page.locator("mat-step-header", has_text=name)


def panel(page, name):
    """A visible expansion panel by its title (a view's team panels hold a panel per
    application too, hidden while the team is collapsed)."""
    # The title may carry Player's "Default" chip (the view's default team, set for Alloy).
    title = re.compile(rf"^\s*{re.escape(name)}(\s*default)?\s*$", re.I)
    header = page.locator("mat-expansion-panel-header").filter(has_text=title).filter(visible=True)
    return page.locator("mat-expansion-panel", has=header), header


def setup(demo, vars):
    player = seeding.module("player")
    player.delete_draft_view(seeding.app(vars["stack"], "player", log=lambda m: None))
    page = demo.page
    page.reload(wait_until="load")
    demo.wait(page.get_by_role("button", name=VIEW, exact=True), timeout_s=30)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1000)


def run(demo, vars):
    page = demo.page

    demo.beat("open")
    demo.click(page.get_by_role("button", name=VIEW, exact=True))
    demo.wait(page.get_by_text(f"Edit View: {VIEW}", exact=True))
    demo.click(step(page, "Applications"))
    apps = page.locator("mat-step-header", has_text="Applications").locator("xpath=..")
    demo.wait(page.get_by_role("button", name="Add New Application"))
    # A 3.07 s still at the end of this beat (qa.md, v2 reviewer fixes, V6): rest on the
    # first application instead.
    demo.hover(panel(page, APPS[0])[1], dwell_s=0.8)

    demo.beat("apps")
    # 1.4 s per application, one per sentence-part: 0.7 s left a 4.6 s still at the end
    # (qa.md, v2 finish, V6).
    for name in APPS:
        _, header = panel(page, name)
        demo.hover(header, dwell_s=1.4)

    demo.beat("teams")
    demo.click(step(page, "Teams"))
    # Kept 1.1 s dwells: the narration runs longer than four quick hovers, and shorter ones
    # left a 3.5 s still at the end (qa.md, V6).
    with demo.keep():
        for name in ("SOC", "Plant OT", "Incident Command", "Exercise Control"):
            _, header = panel(page, name)
            demo.hover(header, dwell_s=1.1)

    demo.beat("soc")
    soc, soc_header = panel(page, "SOC")
    demo.click(soc_header)
    demo.wait(soc.get_by_text("SOC Runbook", exact=True))
    for name in APPS:
        demo.hover(soc.get_by_text(name, exact=True), dwell_s=0.5)

    demo.beat("ic")
    demo.click(soc_header)
    ic, ic_header = panel(page, "Incident Command")
    demo.click(ic_header)
    demo.wait(ic.get_by_text("CITE", exact=True))
    demo.hover(ic.get_by_text("Gallery", exact=True), dwell_s=0.5)
    demo.hover(ic.get_by_text("CITE", exact=True), dwell_s=0.8)

    demo.beat("role")
    demo.hover(ic.get_by_role("combobox", name="Role"), dwell_s=0.8)
    demo.click(ic_header)
    ec, ec_header = panel(page, "Exercise Control")
    demo.click(ec_header)
    demo.wait(ec.get_by_role("combobox", name="Role"))
    with demo.keep():
        demo.hover(ec.get_by_role("combobox", name="Role"), dwell_s=0.6)
        demo.hover(ec.get_by_text("SOC Runbook", exact=True), dwell_s=1.0)
