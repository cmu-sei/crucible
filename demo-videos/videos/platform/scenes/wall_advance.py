"""platform / gallery-advance: the facilitator advances Gallery's exhibit from move 1 to move 2
with the wall's Advance button, then observes Plant OT's wall (the Gallery video's
advance.py, whose setup() and helpers this script loads from that file; REUSES puts it in
this video's content hash).

That scene's `advance` beat ends on one 1 s hover, which left this video's narration on a
still for 3.2 s (QA V6, final render): here the pointer goes over the new move and the cards
that get articles. The leading `before` beat isn't in this video; `observe` is that scene's."""

import importlib.util
from pathlib import Path

REUSES = ["gallery/scenes/advance.py"]

_spec = importlib.util.spec_from_file_location(
    "gallery_advance", Path(__file__).resolve().parents[2] / "gallery" / "scenes" / "advance.py")
_src = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_src)
setup, card = _src.setup, _src.card


def run(demo, vars):
    page = demo.page

    demo.beat("advance")
    demo.hover(page.get_by_text("Move 1, Inject 1"), dwell_s=0.6)
    demo.click(page.get_by_role("button", name="Advance"), submits=True)
    if not demo.dry_run:
        demo.wait(page.get_by_text("Move 2, Inject 0"))
        demo.wait(card(page, "Plant Reports").get_by_role("button", name="Details"))
    demo.hover(page.get_by_text("Move 2, Inject 0") if not demo.dry_run else page.get_by_text("Team:"),
               dwell_s=0.8)
    demo.hover(card(page, "Intel"), dwell_s=0.7)
    demo.hover(card(page, "News"), dwell_s=0.7)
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
