"""gallery / advance: the facilitator (an exhibit manager, observing Incident Command)
advances the exhibit from move 1, inject 1 to move 2 with the wall's Advance button.

Changes state, so setup() puts the exhibit back at move 1, inject 1 first."""

from demo_videos import seeding


def card(page, name):
    return page.locator("mat-card").filter(has=page.get_by_role("heading", name=name, exact=True))


def setup(demo, vars):
    gallery = seeding.module("gallery")
    gallery.set_move(seeding.app(vars["stack"], "gallery", log=lambda m: None))
    demo.page.reload(wait_until="load")
    demo.wait(demo.page.get_by_text("Move 1, Inject 1"), timeout_s=30)
    demo.wait(card(demo.page, "Plant Reports").get_by_text("No articles posted"))


def run(demo, vars):
    page = demo.page

    demo.beat("before")
    demo.hover(page.get_by_text("Move 1, Inject 1"), dwell_s=0.4)
    demo.hover(page.get_by_text("Team:"), dwell_s=0.4)
    demo.hover(card(page, "Intel"), dwell_s=0.3)
    demo.hover(card(page, "Plant Reports").get_by_text("No articles posted"), dwell_s=0.8)

    demo.beat("advance")
    demo.click(page.get_by_role("button", name="Advance"), submits=True)
    if not demo.dry_run:
        demo.wait(page.get_by_text("Move 2, Inject 0"))
        demo.wait(card(page, "Plant Reports").get_by_role("button", name="Details"))
    demo.hover(page.get_by_text("Move 2, Inject 0") if not demo.dry_run else page.get_by_text("Team:"),
               dwell_s=0.6)
    demo.hover(card(page, "Plant Reports"), dwell_s=1.0)

    demo.beat("observe")
    demo.click(page.locator("app-team-selector mat-select"))
    demo.click(page.get_by_role("option", name="OT", exact=True))
    if not demo.dry_run:
        demo.wait(page.get_by_text("Observing:"))
        # The count is the team's combined read state (ot-1 read one report in "participant").
        demo.wait(card(page, "Plant Reports").get_by_text("unread"))
        with demo.keep():
            demo.hover(card(page, "Plant Reports").get_by_text("unread"), dwell_s=0.6)
            demo.hover(card(page, "Plant Reports").get_by_role("button", name="Details"), dwell_s=1.0)
