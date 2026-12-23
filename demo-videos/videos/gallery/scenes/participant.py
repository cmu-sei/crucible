"""gallery / participant: ot-1 (Plant OT) on the wall at move 1: unread counts, a card's
articles in the archive, viewing and marking an article read, search and the source filter.

Changes state (the read mark), so setup() resets the Gallery seed: unread, move 1."""

from demo_videos import seeding

REPORT = "ENG-WS-03 unresponsive in the melt shop engineering office"


def card(page, name):
    return page.locator("mat-card").filter(has=page.get_by_role("heading", name=name, exact=True))


def setup(demo, vars):
    seeding.reset(vars["stack"], "gallery", log=lambda m: None)
    demo.page.reload(wait_until="load")
    demo.wait(card(demo.page, "Plant Reports").get_by_text("1 unread"), timeout_s=30)


def run(demo, vars):
    page = demo.page

    demo.beat("wall")
    demo.hover(card(page, "Intel").get_by_text("2 unread"), dwell_s=0.6)
    demo.hover(card(page, "News").get_by_text("1 unread"), dwell_s=0.3)
    demo.hover(card(page, "Social Media").get_by_text("1 unread"), dwell_s=0.3)
    demo.hover(card(page, "Plant Reports").get_by_text("1 unread"), dwell_s=0.5)
    demo.hover(card(page, "Plant Reports").get_by_role("button", name="Details"), dwell_s=0.4)

    demo.beat("open")
    demo.click(card(page, "Plant Reports").get_by_role("button", name="Details"))
    report = card(page, REPORT)
    demo.wait(report)
    demo.click(report.locator('button[data-wt-title="View article"]'))
    dialog = page.get_by_role("dialog")
    demo.wait(dialog.get_by_role("button", name="Cancel"))
    with demo.keep():
        demo.pause(2.0)
    demo.click(dialog.get_by_role("button", name="Cancel"))

    demo.beat("read")
    demo.click(report.locator('button[data-wt-title="Mark as read"]'), submits=True)
    demo.click(page.locator('button[data-wt-title="Wall"]'))
    with demo.hidden():  # the wall reloads its cards
        demo.wait(card(page, "Plant Reports").get_by_role("button", name="Details"))
    demo.hover(card(page, "Plant Reports").get_by_role("button", name="Details"), dwell_s=0.8)

    demo.beat("search")
    demo.click(page.locator('button[data-wt-title="Archive"]'))
    demo.click(page.locator("mat-select").filter(has_text="Plant Reports"))  # the card filter stays
    demo.click(page.get_by_role("option", name="All Cards"))
    box = page.get_by_placeholder("Search the Archive")
    demo.type(box, "LockHarbor")
    demo.wait(card(page, "Ransomware identified as LockHarbor"))
    demo.hover(card(page, "Ransomware identified as LockHarbor").get_by_role("heading"), dwell_s=0.8)
    demo.click(page.locator('button[data-wt-title="Clear Search"]'))

    demo.beat("filter")
    demo.click(page.locator("button.filter-button", has_text="Social"))
    post = card(page, "Office staff post about being locked out of email")
    demo.wait(post)
    with demo.keep():
        demo.hover(post.get_by_role("heading"), dwell_s=0.6)
        demo.hover(post.locator('button[data-wt-title="View article"]'), dwell_s=0.8)  # off the headline
