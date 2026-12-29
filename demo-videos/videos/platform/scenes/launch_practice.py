"""platform / alloy-launch: SOC Analyst 1 launches "Brightwater SOC practice range" from My
Events and follows it to Player (the Alloy video's launch.py, whose setup() and helpers this
script loads from that file; REUSES puts it in this video's content hash).

The one change is the `list` beat: the Alloy video's three hovers (about 4 s) left this
video's 12 s of narration on a frozen still (QA V6), so the pointer stays longer on the event,
its description and its duration. Everything else is that scene's run(), unchanged."""

import importlib.util
from pathlib import Path

from demo_videos.recorder import css_init_js

REUSES = ["alloy/scenes/launch.py"]

_spec = importlib.util.spec_from_file_location(
    "alloy_launch", Path(__file__).resolve().parents[2] / "alloy" / "scenes" / "launch.py")
_src = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_src)
setup, status = _src.setup, _src.status
TEMPLATE, EVENT_VIEW, DESCRIPTION = _src.TEMPLATE, _src.EVENT_VIEW, _src.DESCRIPTION
PLAYER_CAMERA_CSS = _src.PLAYER_CAMERA_CSS


def run(demo, vars):
    page = demo.page
    live = not demo.dry_run  # a dry run doesn't launch

    demo.beat("list")
    demo.hover(page.get_by_text("My Events", exact=True), dwell_s=1.5)
    demo.hover(page.get_by_text(TEMPLATE, exact=True), dwell_s=2.0)
    demo.hover(page.get_by_text(DESCRIPTION, exact=True), dwell_s=2.5)
    demo.hover(page.get_by_text("Duration (Hours)", exact=True), dwell_s=1.5)
    demo.hover(page.get_by_text(DESCRIPTION, exact=True), dwell_s=1.2)
    demo.hover(page.get_by_text(TEMPLATE, exact=True), dwell_s=1.5)

    demo.beat("open")
    demo.click(page.get_by_text(TEMPLATE, exact=True))
    launch = page.get_by_role("button", name="Launch", exact=True)
    with demo.hidden():
        demo.wait(launch, timeout_s=20)
        page.wait_for_load_state("networkidle")
    demo.hover(page.get_by_text(DESCRIPTION, exact=True), dwell_s=1.0)
    demo.hover(page.get_by_text("Duration: 4 hours", exact=True), dwell_s=1.0)

    demo.beat("launch")
    demo.hover(launch, dwell_s=1.5)
    demo.click(launch, submits=True)
    if live:
        demo.wait(page.get_by_text("Status: Creating", exact=True), timeout_s=3)
        demo.hover(status(page), dwell_s=1.2)

    demo.beat("planning")
    if live:
        with demo.hidden():
            demo.wait(page.get_by_text("Status: Planning", exact=True), timeout_s=120)
        demo.hover(page.get_by_text("Please wait!", exact=True), dwell_s=1.2)
        demo.hover(status(page), dwell_s=1.5)

    demo.beat("applying")
    if live:
        with demo.hidden():
            demo.wait(page.get_by_text("Status: Applying", exact=True), timeout_s=120)
        demo.hover(page.get_by_text("Please wait!", exact=True), dwell_s=1.5)
        demo.hover(status(page), dwell_s=2.0)

    demo.beat("active")
    if live:
        open_event = page.get_by_role("button", name="Open Event")
        with demo.hidden():
            demo.wait(open_event, timeout_s=120)
            page.wait_for_timeout(800)
        demo.hover(page.locator("label.duration-label, label.duration-label-warn").first, dwell_s=1.5)
        demo.hover(page.get_by_role("button", name="End Event"), dwell_s=0.8)
        demo.hover(open_event, dwell_s=1.0)

    demo.beat("player")
    if live:
        page.context.add_init_script(css_init_js(PLAYER_CAMERA_CSS))  # every frame of the next page
        demo.click(open_event)
        title = page.get_by_text(EVENT_VIEW, exact=True).first
        with demo.hidden():  # Alloy hands over to Player (same sign-in), which loads the view
            demo.wait(page.get_by_text("SOC Runbook", exact=True).first, timeout_s=60)
            demo.wait(title, timeout_s=30)
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(1500)  # the Gallery tab fills in
        # Not the view's title (Player shows the full name in a tooltip on hover) and not
        # "Team:" (its tooltip shows the team's id): the pointer walks the app tabs only.
        demo.hover(page.get_by_text("Gallery", exact=True).first, dwell_s=1.5)
        with demo.keep():  # walk the tabs; none is opened
            demo.hover(page.get_by_text("CITE", exact=True).first, dwell_s=1.2)
            demo.hover(page.get_by_text("SOC Runbook", exact=True).first, dwell_s=1.2)
            demo.hover(page.get_by_text("Gallery", exact=True).first, dwell_s=1.6)
