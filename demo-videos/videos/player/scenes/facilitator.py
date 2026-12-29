"""player / facilitator: the facilitator opens the view on Exercise Control (four tabs), then
picks Incident Command (Gallery and CITE) and Plant OT (three tabs) from the team menu.

Picking a team makes it the facilitator's primary team (saved by Player; only the user can
change it, not the admin), so setup() picks Exercise Control again off camera if an earlier
take left another team. setup() also deletes the brief the files scene uploaded (and its
SOC tab), so a take leaves the seeded view as the seed made it."""

from demo_videos import seeding


def tab(page, name):
    return page.locator("mat-sidenav, .mat-drawer").first.get_by_text(name, exact=True)


def team_name(page):
    return page.locator("mat-toolbar .team-name")


def setup(demo, vars):
    player = seeding.module("player")
    player.delete_brief(seeding.app(vars["stack"], "player", log=lambda m: None))
    page = demo.page
    demo.wait(team_name(page), timeout_s=30)
    if team_name(page).inner_text().strip() != "Exercise Control":
        page.locator('button[aria-label="Select a Team"]').click()
        page.get_by_role("menuitem", name="Exercise Control", exact=True).click()
        page.wait_for_timeout(1000)
        page.reload(wait_until="load")
    demo.wait(team_name(page).get_by_text("Exercise Control"), timeout_s=30)
    demo.wait(tab(page, "SOC Runbook"), timeout_s=30)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def pick(demo, page, team, last_tab):
    demo.click(page.locator('button[aria-label="Select a Team"]'))
    demo.click(page.get_by_role("menuitem", name=team, exact=True), submits=True)
    if demo.dry_run:
        page.keyboard.press("Escape")
        return
    with demo.hidden():  # the view reloads for the new team
        demo.wait(team_name(page).get_by_text(team, exact=True))
        demo.wait(tab(page, last_tab))
        page.wait_for_load_state("networkidle")


def run(demo, vars):
    page = demo.page

    demo.beat("control")
    demo.hover(team_name(page), dwell_s=0.6)
    for name in ("Gallery", "CITE", "Virtual Machines", "SOC Runbook"):
        demo.hover(tab(page, name), dwell_s=0.3)

    demo.beat("menu")
    demo.click(page.locator('button[aria-label="Select a Team"]'))
    menu = page.get_by_role("menu")
    demo.wait(menu)
    for name in ("SOC", "Plant OT", "Incident Command"):
        demo.hover(menu.get_by_role("menuitem", name=name, exact=True), dwell_s=0.3)
    demo.key("Escape")

    demo.beat("ic")
    pick(demo, page, "Incident Command", "CITE")
    demo.hover(team_name(page), dwell_s=0.5)
    demo.hover(tab(page, "Gallery"), dwell_s=0.4)
    demo.hover(tab(page, "CITE"), dwell_s=0.4)
    demo.move((1000, 450))
    demo.pause(1.0)

    demo.beat("ot")
    pick(demo, page, "Plant OT", "Virtual Machines")
    demo.hover(team_name(page), dwell_s=0.6)
    demo.hover(tab(page, "Virtual Machines"), dwell_s=0.8)

    demo.beat("users")
    demo.click(page.locator('mat-toolbar button[aria-label="Users"]').first)
    dialog = page.get_by_role("dialog")
    demo.wait(dialog.get_by_text("Exercise Control", exact=True))
    for name in ("Exercise Control", "Incident Command", "Plant OT", "SOC"):
        demo.hover(dialog.get_by_text(name, exact=True), dwell_s=0.4)
    with demo.keep():
        demo.hover(dialog.get_by_role("button", name="Close"), dwell_s=1.2)
