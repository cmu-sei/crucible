"""gallery / news: ic-1 (Incident Command) at move 2 opens the News card and views the local
news story about the line going down.

Starts from move 2 with nothing read: setup() resets the seed and sets move 2, inject 0
(what the facilitator's Advance does in the previous scene)."""

from demo_videos import seeding

STORY = "Line down at Brightwater Steel Works, crews sent home"
REPORTER = "Reporter asks whether the shutdown is a cyberattack"


def card(page, name):
    return page.locator("mat-card").filter(has=page.get_by_role("heading", name=name, exact=True))


def setup(demo, vars):
    stack = vars["stack"]
    seeding.reset(stack, "gallery", log=lambda m: None)
    seeding.module("gallery").set_move(seeding.app(stack, "gallery", log=lambda m: None), 2, 0)
    demo.page.reload(wait_until="load")
    demo.wait(demo.page.get_by_text("Move 2, Inject 0"), timeout_s=30)
    demo.wait(card(demo.page, "News").get_by_text("unread"))


def run(demo, vars):
    page = demo.page

    demo.beat("wall")
    demo.hover(page.get_by_text("Move 2, Inject 0"), dwell_s=0.4)
    demo.hover(card(page, "Intel").get_by_text("unread"), dwell_s=0.3)
    demo.hover(card(page, "News").get_by_text("unread"), dwell_s=0.5)
    demo.hover(card(page, "News").get_by_role("button", name="Details"), dwell_s=0.4)  # off the badge

    demo.beat("story")
    demo.click(card(page, "News").get_by_role("button", name="Details"))
    story = card(page, STORY)
    demo.wait(story)
    demo.click(story.locator('button[data-wt-title="View article"]'))
    dialog = page.get_by_role("dialog")
    demo.wait(dialog.get_by_role("button", name="Cancel"))
    with demo.keep():
        demo.pause(1.2)
        demo.hover(dialog.get_by_role("button", name="Cancel"), dwell_s=1.0)  # the next beat closes it

    demo.beat("reporter")
    demo.click(dialog.get_by_role("button", name="Cancel"))
    with demo.keep():
        demo.hover(card(page, REPORTER).get_by_role("heading"), dwell_s=0.6)
        demo.hover(card(page, REPORTER).locator('button[data-wt-title="View article"]'), dwell_s=1.0)  # off the headline
