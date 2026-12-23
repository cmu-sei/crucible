"""blueprint / moves: the Moves tab, moves 0 (Briefing) to 3 (Recovery) with their start
offsets and situation times.

Reads only. setup() re-runs the seed and opens the Moves tab off camera."""

from demo_videos import seeding


def nav(page, name):
    return page.locator("mat-drawer mat-list-item").filter(has=page.get_by_text(name, exact=True))


def setup(demo, vars):
    seeding.module("blueprint").seed(seeding.app(vars["stack"], "blueprint", log=lambda m: None))
    page = demo.page
    page.reload(wait_until="load")
    nav(page, "Info").click()
    page.wait_for_timeout(1000)
    nav(page, "Moves").click()
    demo.wait(page.get_by_role("cell", name="Recovery", exact=True), timeout_s=30)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def run(demo, vars):
    page = demo.page

    def row(desc):
        return page.get_by_role("row").filter(has=page.get_by_role("cell", name=desc, exact=True))

    demo.beat("moves")
    demo.hover(nav(page, "Moves"), dwell_s=0.4)
    demo.hover(page.get_by_role("cell", name="Briefing", exact=True), dwell_s=0.7)
    for desc in ("Detection", "Containment", "Recovery"):
        demo.hover(page.get_by_role("cell", name=desc, exact=True), dwell_s=0.5)

    demo.beat("times")
    demo.hover(page.get_by_role("columnheader", name="Start Time"), dwell_s=0.5)
    demo.hover(row("Recovery").get_by_text("+ 06:00:00"), dwell_s=0.8)
    with demo.keep():
        demo.hover(row("Recovery").get_by_text("16 Mar 2027 14:00 UTC"), dwell_s=0.6)
        demo.hover(row("Recovery").locator("button").first, dwell_s=1.0)
