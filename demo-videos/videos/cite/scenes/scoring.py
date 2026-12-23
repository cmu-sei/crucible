"""cite / scoring: soc-1 opens the scoresheet for move 1, picks one answer per category
(8 + 16 + 0 + 16 = 40) and submits.

Scores and submits (saved), so setup() empties and reopens SOC's move 1 submission and puts
the evaluation at move 1 first."""

from demo_videos import seeding

ANSWERS = {
    "pick": ("Some business services slowed", "Engineering files encrypted"),
    "more": ("No safety concern", "Restore time unknown"),
}


def option(page, text):
    return page.locator("mat-checkbox").filter(has_text=text)


def setup(demo, vars):
    cite = seeding.module("cite")
    s = seeding.app(vars["stack"], "cite", log=lambda m: None)
    cite.set_move(s)
    cite.set_team_score(s, scored=False)
    page = demo.page
    # a fresh load on the dashboard (CITE remembers the last section and move shown)
    page.goto(page.url.split("?")[0] + f"?evaluation={cite.EVALUATION_ID}&section=dashboard", wait_until="load")
    demo.wait(page.get_by_text("Detection", exact=True), timeout_s=30)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1000)


def run(demo, vars):
    page = demo.page

    demo.beat("sheet")
    demo.click(page.locator('button[data-wt-title="Scoresheet"]'))
    demo.wait(option(page, "No effect on operations"))
    demo.hover(page.get_by_text("Functional impact", exact=True), dwell_s=0.5)
    demo.hover(page.get_by_text("Answered 0 of 4", exact=True), dwell_s=0.6)
    demo.hover(page.get_by_text("Information impact", exact=True), dwell_s=0.4)
    demo.hover(page.get_by_text("Functional impact", exact=True), dwell_s=0.4)
    demo.hover(page.get_by_text("Answered 0 of 4", exact=True), dwell_s=0.4)

    demo.beat("pick")
    for text in ANSWERS["pick"]:
        demo.click(option(page, text).locator("input"), submits=True)
        if not demo.dry_run:
            demo.wait(lambda t=text: option(page, t).locator("input").is_checked())
        demo.hover(page.locator(".score-value").first, dwell_s=0.4)
    # the narration names each pick's points: point at them
    demo.hover(option(page, "Some business services slowed"), dwell_s=0.5)
    demo.hover(page.get_by_text("Functional impact", exact=True), dwell_s=0.4)
    demo.hover(option(page, "Engineering files encrypted"), dwell_s=0.5)
    demo.hover(page.get_by_text("Information impact", exact=True), dwell_s=0.4)
    demo.hover(page.locator(".score-value").first, dwell_s=0.4)

    demo.beat("more")
    demo.scroll(page.get_by_text("Safety impact", exact=True), to=option(page, "Can't be restored from backups"))
    for text in ANSWERS["more"]:
        demo.click(option(page, text).locator("input"), submits=True)
        if not demo.dry_run:
            demo.wait(lambda t=text: option(page, t).locator("input").is_checked())
    demo.hover(page.get_by_text("Recoverability", exact=True), dwell_s=0.4)
    demo.hover(option(page, "No safety concern"), dwell_s=0.4)
    demo.hover(page.get_by_text("Safety impact", exact=True), dwell_s=0.4)
    demo.hover(option(page, "Restore time unknown"), dwell_s=0.4)
    demo.hover(page.get_by_text("Recoverability", exact=True), dwell_s=0.4)

    demo.beat("summary")
    demo.hover(page.locator(".score-value").first, dwell_s=0.8)
    if not demo.dry_run:
        demo.wait(page.locator("li.score-chip").filter(has_text="Team 40"))
    demo.hover(page.locator("h2.level-name", has_text="Level 1 - Medium"), dwell_s=0.6)
    demo.hover(page.locator("li.score-chip").filter(has_text="Group Avg"), dwell_s=0.6)
    # park beside the summary, off the chips the viewer is reading
    demo.hover(page.get_by_text("30-54.99", exact=True), dwell_s=0.6)

    demo.beat("submit")
    demo.click(page.get_by_role("button", name="Submit", exact=True), submits=True)
    if not demo.dry_run:
        demo.wait(page.get_by_role("button", name="Reopen", exact=True))
        with demo.keep():
            demo.hover(page.get_by_role("button", name="Reopen", exact=True), dwell_s=0.8)
            # end on the status, not on Reopen (its tooltip would stay up)
            demo.hover(page.get_by_text("Submitted", exact=True), dwell_s=0.8)
