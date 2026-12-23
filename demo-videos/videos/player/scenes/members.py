"""player / members: the admin opens the SOC team's users dialog in the seeded view: the two
analysts (the team's own role) and the facilitator (membership role Observer).

Reads only."""

import re

VIEW = "Brightwater Ransomware Exercise"


def panel(page, name):
    """A visible expansion panel by its title (a view's team panels hold a panel per
    application too, hidden while the team is collapsed)."""
    # The title may carry Player's "Default" chip (the view's default team, set for Alloy).
    title = re.compile(rf"^\s*{re.escape(name)}(\s*default)?\s*$", re.I)
    header = page.locator("mat-expansion-panel-header").filter(has_text=title).filter(visible=True)
    return page.locator("mat-expansion-panel", has=header), header


def setup(demo, vars):
    page = demo.page
    page.get_by_role("button", name=VIEW, exact=True).click()
    page.locator("mat-step-header", has_text="Teams").click()
    soc, header = panel(page, "SOC")
    header.click()
    soc.get_by_role("button", name="Users").wait_for()
    soc.get_by_role("button", name="Users").scroll_into_view_if_needed()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1000)


def run(demo, vars):
    page = demo.page
    soc, _ = panel(page, "SOC")

    demo.beat("users")
    demo.click(soc.get_by_role("button", name="Users"))
    dialog = page.get_by_role("dialog")
    demo.wait(dialog.get_by_text("Add or Remove Users for team SOC"))
    with demo.hidden():
        page.wait_for_load_state("networkidle")
    demo.hover(dialog.get_by_text("SOC Analyst 1", exact=True), dwell_s=0.5)
    demo.hover(dialog.get_by_text("SOC Analyst 2", exact=True), dwell_s=0.5)
    row = dialog.get_by_role("row").filter(has_text="SOC Analyst 2")
    demo.hover(row.get_by_role("combobox"), dwell_s=0.8)

    demo.beat("observer")
    row = dialog.get_by_role("row").filter(has_text="Exercise Facilitator")
    demo.hover(row.get_by_text("Exercise Facilitator", exact=True), dwell_s=0.5)
    demo.hover(row.get_by_role("combobox"), dwell_s=1.0)
    # The analysts' "None" next to the facilitator's Observer: movement instead of a 3.1 s
    # still (qa.md, v2 finish, V6).
    analyst = dialog.get_by_role("row").filter(has_text="SOC Analyst 1")
    demo.hover(analyst.get_by_role("combobox"), dwell_s=0.8)
    with demo.keep():
        demo.hover(row.get_by_role("combobox"), dwell_s=1.0)
    demo.hover(dialog.get_by_role("button", name="Done", exact=True), dwell_s=0.4)
