"""platform / gallery-wall: ot-1 (Plant OT) on Gallery's wall at move 1, then the melt shop
report open (the Gallery video's participant.py, whose setup() and helpers this script loads
from that file; REUSES puts it in this video's content hash).

That scene's `wall` beat hovers the four unread counts for about 2 s, which left this video's
9 s of narration on a still for 3.6 s (QA V6, final render): here the pointer stays longer on
each card the narration names. The `open` beat is that scene's; the later beats (read mark,
search, filter) aren't in this video."""

import importlib.util
from pathlib import Path

REUSES = ["gallery/scenes/participant.py"]

_spec = importlib.util.spec_from_file_location(
    "gallery_participant", Path(__file__).resolve().parents[2] / "gallery" / "scenes" / "participant.py")
_src = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_src)
setup, card, REPORT = _src.setup, _src.card, _src.REPORT


def run(demo, vars):
    page = demo.page

    demo.beat("wall")
    demo.hover(card(page, "Intel").get_by_role("heading", name="Intel", exact=True), dwell_s=0.8)
    demo.hover(card(page, "Intel").get_by_text("2 unread"), dwell_s=0.8)
    demo.hover(card(page, "News").get_by_text("1 unread"), dwell_s=0.8)
    demo.hover(card(page, "Social Media").get_by_text("1 unread"), dwell_s=0.8)
    demo.hover(card(page, "Plant Reports").get_by_role("heading", name="Plant Reports", exact=True),
               dwell_s=0.8)
    demo.hover(card(page, "Plant Reports").get_by_text("1 unread"), dwell_s=0.8)
    demo.hover(card(page, "Plant Reports").get_by_role("button", name="Details"), dwell_s=0.6)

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
