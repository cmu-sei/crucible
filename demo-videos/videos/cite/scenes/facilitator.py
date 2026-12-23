"""cite / facilitator: the facilitator (Exercise Control, an evaluation Facilitator) opens
the aggregate report for move 1, shows which teams picked which answer, and advances the
evaluation to move 2.

Advances the move (saved), so setup() puts the evaluation back at move 1, with SOC's move 1
submitted (what `scoring` leaves)."""

import re

from demo_videos import seeding


def setup(demo, vars):
    cite = seeding.module("cite")
    s = seeding.app(vars["stack"], "cite", log=lambda m: None)
    cite.set_move(s)
    cite.set_team_score(s, scored=True)
    page = demo.page
    # a fresh load on the dashboard (CITE remembers the last section and move shown)
    page.goto(page.url.split("?")[0] + f"?evaluation={cite.EVALUATION_ID}&section=dashboard", wait_until="load")
    demo.wait(page.get_by_text("Detection", exact=True), timeout_s=30)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1000)


def category(page, name):
    """One category block of the aggregate report, by its title."""
    return page.locator(".category-header", has_text=name).locator("xpath=..")


def run(demo, vars):
    page = demo.page

    demo.beat("report")
    demo.hover(page.get_by_text("EXCON", exact=True), dwell_s=0.6)
    demo.click(page.locator('button[data-wt-title="Aggregate Report"]'))
    demo.wait(page.get_by_text("Team Submissions Report", exact=False))
    with demo.hidden():
        page.wait_for_load_state("networkidle")
    demo.hover(page.get_by_text("Move 1", exact=True), dwell_s=0.5)
    demo.hover(page.get_by_text(re.compile(r"^\s*4\s*teams\s*$")), dwell_s=0.6)
    demo.hover(page.get_by_text("Functional impact", exact=True), dwell_s=0.4)
    demo.hover(page.get_by_text("Some business services slowed", exact=True), dwell_s=0.5)
    demo.hover(page.get_by_text("Information impact", exact=True), dwell_s=0.4)
    demo.hover(page.get_by_text("Move 1", exact=True), dwell_s=0.4)

    demo.beat("split")
    info = category(page, "Information impact")
    demo.scroll(page.get_by_text("Functional impact", exact=True), to=info.get_by_text("Control or safety data lost", exact=True))
    demo.hover(info.get_by_text("Business data exposed", exact=True), dwell_s=0.6)
    demo.hover(info.locator(".name-chip", has_text="IC"), dwell_s=0.6)
    demo.hover(info.get_by_text("Engineering files encrypted", exact=True), dwell_s=0.6)
    demo.hover(info.locator(".name-chip", has_text="OT"), dwell_s=0.4)
    demo.hover(info.locator(".name-chip", has_text="SOC"), dwell_s=0.6)

    demo.beat("advance")
    advance = page.locator("button.advance-button")
    demo.wait(advance)
    demo.click(advance)
    dialog = page.get_by_role("dialog")
    demo.wait(dialog.get_by_text("Advance to the next Move?").first)
    demo.click(dialog.get_by_role("button", name="Yes", exact=True), submits=True)
    if demo.dry_run:  # the click above was skipped: close the dialog instead
        demo.click(dialog.get_by_role("button", name="No", exact=True))
    if not demo.dry_run:
        demo.wait(page.get_by_text("Move 2 of 3", exact=False))
    demo.click(page.locator('button[data-wt-title="Dashboard"]'))
    if not demo.dry_run:
        demo.wait(page.get_by_text("Containment", exact=True))
        with demo.keep():
            demo.hover(page.get_by_text("Containment", exact=True), dwell_s=0.8)
            demo.hover(page.get_by_text("Previous Moves", exact=True), dwell_s=0.8)
