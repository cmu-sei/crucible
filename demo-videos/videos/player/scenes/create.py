"""player / create: the admin creates the view "Brightwater Tabletop Drill": name and
description, the Virtual Machines application from its template, and a team "Incident
Command" with that application and Incident Command Lead 1.

Creates a view on camera (Player saves each field as it changes, so nothing here is a
single "submit"; dry runs create it too). setup() deletes the view left by an earlier take,
by name, through the seed helper (as does every seed run)."""

import re

from demo_videos import seeding

NAME = "Brightwater Tabletop Drill"
DESCRIPTION = "A one-hour drill for Incident Command."
TEAM = "Incident Command"
MEMBER = "Incident Command Lead 1"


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
    demo.wait(page.get_by_role("button", name="Brightwater Ransomware Exercise", exact=True), timeout_s=30)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1000)


def run(demo, vars):
    page = demo.page

    demo.beat("new")
    demo.hover(page.get_by_role("button", name="Brightwater Ransomware Exercise", exact=True), dwell_s=0.8)
    demo.hover(page.get_by_text("Allegheny Regional Cyber Response Team", exact=False).first, dwell_s=0.8)
    demo.hover(page.locator('button[aria-label="Add a new View"]'), dwell_s=0.6)
    demo.click(page.locator('button[aria-label="Add a new View"]'))
    name = page.get_by_role("textbox", name="Name (required)", exact=True)
    demo.wait(page.get_by_text("Edit View: New View", exact=True))
    demo.hover(name, dwell_s=0.6)

    demo.beat("name")
    demo.type(name, NAME, clear=True)
    demo.type(page.get_by_role("textbox", name="Description (required)", exact=True), DESCRIPTION, clear=True)
    demo.key("Tab")
    demo.wait(page.get_by_text(f"Edit View: {NAME}", exact=True))
    demo.hover(page.get_by_text(f"Edit View: {NAME}", exact=True), dwell_s=0.5)

    demo.beat("app")
    demo.click(step(page, "Applications"))
    demo.click(page.get_by_role("button", name="Add New Application"))
    demo.click(page.get_by_role("menuitem", name="Templates"))
    demo.click(page.get_by_role("menuitem", name="Virtual Machines"))
    app, app_header = panel(page, "Virtual Machines")
    demo.wait(app.get_by_text("Application Template", exact=True))
    demo.hover(app.get_by_role("combobox", name="Application Template"), dwell_s=0.6)
    demo.click(app_header)  # collapse it again (its fields show the template's address)

    demo.beat("team")
    demo.click(step(page, "Teams"))
    admin_panel, admin_header = panel(page, "Admin")
    demo.hover(admin_header, dwell_s=0.8)
    demo.click(page.get_by_role("button", name="Add New Team"))
    team, _ = panel(page, "New Team")
    demo.wait(team.get_by_role("textbox", name="Team Name (required)"))
    demo.type(team.get_by_role("textbox", name="Team Name (required)"), TEAM, clear=True)
    demo.key("Tab")

    demo.beat("members")
    team, _ = panel(page, TEAM)
    demo.wait(team.get_by_role("button", name="Add Application"))
    demo.click(team.get_by_role("button", name="Add Application"))
    demo.click(page.get_by_role("menuitem", name="Virtual Machines"))
    demo.wait(team.get_by_text("Virtual Machines", exact=True))
    demo.click(team.get_by_role("button", name="Users"))
    dialog = page.get_by_role("dialog")
    demo.wait(dialog.get_by_text(f"Add or Remove Users for team {TEAM}"))
    # All Users pages five at a time, and a stack with many users puts the member on a
    # later page: search for them first
    demo.type(dialog.get_by_role("textbox").first, "Incident Command", clear=True)
    row = dialog.get_by_role("row").filter(has_text=MEMBER)
    demo.wait(row)
    demo.click(row.get_by_role("button").last)
    demo.wait(dialog.locator("mat-table, table").last.get_by_text(MEMBER))
    with demo.keep():
        demo.pause(1.0)
    demo.click(dialog.get_by_role("button", name="Done", exact=True))
