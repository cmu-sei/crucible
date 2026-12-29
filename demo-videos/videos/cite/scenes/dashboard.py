"""cite / dashboard: soc-1 reads the move 1 situation, ticks one of the team's actions,
and opens the Duties and Roles panels.

Ticks an action (saved), so setup() unchecks SOC's actions and puts the evaluation at
move 1 first."""

from demo_videos import seeding

ACTION = "Pull sign-in logs for OFF-WS-12"


def panel(page, title):
    header = page.locator("mat-expansion-panel-header", has_text=title)
    return page.locator("mat-expansion-panel", has=header), header


def setup(demo, vars):
    cite = seeding.module("cite")
    s = seeding.app(vars["stack"], "cite", log=lambda m: None)
    cite.set_move(s)
    cite.reset_actions(s)
    page = demo.page
    # a fresh load on the dashboard (CITE remembers the last section and move shown)
    page.goto(page.url.split("?")[0] + f"?evaluation={cite.EVALUATION_ID}&section=dashboard", wait_until="load")
    demo.wait(page.get_by_text("Detection", exact=True), timeout_s=30)
    demo.wait(page.locator("mat-expansion-panel-header", has_text="Actions (4)"), timeout_s=30)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1000)


def run(demo, vars):
    page = demo.page
    card = page.locator("mat-card.situation-card")

    demo.beat("situation")
    demo.hover(page.get_by_text("Team:", exact=False).first, dwell_s=0.4)
    demo.hover(card.get_by_text("Detection", exact=True), dwell_s=0.6)
    demo.hover(card.get_by_text("suspicious sign-in", exact=False), dwell_s=0.8)
    demo.hover(card.get_by_text("Tuesday", exact=False), dwell_s=0.6)
    demo.hover(card.get_by_text("suspicious sign-in", exact=False), dwell_s=0.4)
    demo.hover(card.get_by_text("Detection", exact=True), dwell_s=0.4)
    demo.hover(card.get_by_text("Tuesday", exact=False), dwell_s=0.4)

    demo.beat("actions")
    actions, actions_header = panel(page, "Actions (4)")
    demo.click(actions_header)
    box = actions.locator("mat-checkbox").filter(has_text=ACTION)
    demo.wait(box)
    demo.hover(actions.locator("mat-checkbox").first, dwell_s=0.4)
    demo.click(box.locator("input"), submits=True)
    if not demo.dry_run:
        demo.wait(lambda: box.locator("input").is_checked())
    with demo.keep():
        demo.hover(actions.locator("mat-checkbox").last, dwell_s=0.8)

    demo.beat("duties")
    demo.click(actions_header)  # fold it again
    duties, duties_header = panel(page, "Duties (3)")
    demo.click(duties_header)
    demo.wait(duties.get_by_text("Lead analyst", exact=True))
    demo.hover(duties.get_by_text("Lead analyst", exact=True), dwell_s=0.5)
    demo.hover(duties.get_by_text("Liaison to Incident Command", exact=True), dwell_s=0.5)
    demo.hover(duties.get_by_text("Scribe", exact=True), dwell_s=0.6)

    demo.beat("roles")
    demo.click(duties_header)
    roles, roles_header = panel(page, "Roles (2)")
    demo.click(roles_header)
    demo.wait(roles.get_by_text("Submitter", exact=True))
    with demo.keep():
        demo.hover(roles.get_by_text("SOC Analyst 1", exact=True), dwell_s=0.5)
        demo.hover(roles.locator("mat-form-field").filter(has_text="Submitter"), dwell_s=0.7)
        demo.hover(roles.locator("mat-form-field").filter(has_text="Contributor"), dwell_s=0.8)
