"""blueprint / integrations: what the push will send (the Gallery cards, the scoring model with
its team preview, the Player tabs). The push itself is the next scene (push.py).

Reads only. setup() re-runs the seed and opens the Gallery Cards tab off camera."""

from demo_videos import seeding


def nav(page, name):
    return page.locator("mat-drawer mat-list-item").filter(has=page.get_by_text(name, exact=True))


def setup(demo, vars):
    seeding.module("blueprint").seed(seeding.app(vars["stack"], "blueprint", log=lambda m: None))
    page = demo.page
    page.reload(wait_until="load")
    nav(page, "Gallery Cards").click()
    demo.wait(page.get_by_role("cell", name="Plant Reports", exact=True), timeout_s=30)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def run(demo, vars):
    page = demo.page

    demo.beat("cards")
    demo.hover(nav(page, "Gallery Cards"), dwell_s=0.5)
    demo.hover(page.get_by_role("columnheader", name="Description"), dwell_s=0.7)
    for name in ("Intel", "News", "Plant Reports"):
        demo.hover(page.get_by_role("cell", name=name, exact=True), dwell_s=0.7)
    demo.hover(page.get_by_text("Reports from the mill's control rooms", exact=True), dwell_s=0.8)

    demo.beat("scoring")
    demo.click(nav(page, "Scoring Model"))
    with demo.hidden():
        demo.wait(page.get_by_text("What a Team Sees", exact=True))
    demo.hover(page.get_by_text("Brightwater Ransomware impact", exact=True).first, dwell_s=0.6)
    demo.hover(page.get_by_text("1. Functional impact", exact=True).last, dwell_s=0.6)
    demo.hover(page.get_by_text("A production line has stopped", exact=True).last, dwell_s=0.8)

    demo.beat("apps")
    demo.click(nav(page, "Player Apps"))
    header = page.locator("mat-expansion-panel-header", has_text="Player Applications")
    with demo.hidden():
        demo.wait(header)
    demo.click(header)
    apps = page.locator("mat-expansion-panel").filter(has=header)
    demo.wait(apps.get_by_role("cell", name="Gallery", exact=True).first)
    demo.hover(apps.get_by_role("cell", name="Gallery", exact=True).first, dwell_s=0.5)
    demo.hover(apps.get_by_role("cell", name="CITE", exact=True).first, dwell_s=0.5)
    demo.hover(page.get_by_text("{galleryUrl}", exact=False).first, dwell_s=0.8)
    demo.hover(page.get_by_text("{citeUrl}", exact=False).first, dwell_s=1.0)
