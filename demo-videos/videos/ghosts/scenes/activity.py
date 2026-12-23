"""ghosts / activity: the activity of ENG-WS-03 (seeded: what its client would have
reported on 17 Nov 2026), then the Engineers group's combined activity.

Read-only. setup() reports a check-in for every machine (seed.ghosts.check_in), so the
list shows them Up, then waits for it."""

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("ghosts_common", Path(__file__).with_name("_common.py"))
ui = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ui)

from demo_videos import seeding  # noqa: E402



def setup(demo, vars):
    seeding.module("ghosts").check_in(seeding.app(vars["stack"], "ghosts", log=lambda m: None))
    page = demo.page
    page.reload(wait_until="load")
    demo.wait(ui.row(page, "ENG-WS-03"), timeout_s=30)
    ui.settle(page)


def run(demo, vars):
    page = demo.page
    dlg = ui.dialog(page)

    demo.beat("machine")
    demo.click(ui.row(page, "ENG-WS-03").get_by_role("button", name="Machine actions"))
    demo.click(ui.menu_item(page, "View Activity"))
    with demo.hidden():
        demo.wait(dlg.get_by_text("Furnace 1 thermocouple trend.xlsx", exact=True))
        page.wait_for_timeout(400)
    demo.hover(dlg.get_by_role("heading", name="Activity for ENG-WS-03"), dwell_s=0.8)
    demo.hover(dlg.get_by_role("cell", name="BrowserChrome", exact=True), dwell_s=0.6)
    demo.hover(dlg.get_by_text("https://intranet.brightwater-steel.example/engineering/drawings", exact=True),
               dwell_s=0.8)
    demo.hover(dlg.get_by_text("RE: Line 2 speed trim change", exact=True), dwell_s=0.8)
    demo.hover(dlg.get_by_text("tail -n 50 /var/log/historian/collector.log", exact=True), dwell_s=0.8)

    demo.beat("noise")
    demo.hover(dlg.get_by_text("Change request CR-2291 - descaler timing.docx", exact=True), dwell_s=0.8)
    demo.hover(dlg.get_by_text("show status", exact=True), dwell_s=0.8)
    demo.hover(dlg.get_by_role("cell", name="Rdp", exact=True), dwell_s=0.8)
    demo.hover(dlg.get_by_role("columnheader", name="Timestamp", exact=True), dwell_s=1.0)
    demo.click(dlg.get_by_role("button", name="Close", exact=True))
    demo.wait(lambda: dlg.count() == 0)

    demo.beat("group")
    demo.click(page.get_by_role("button", name="Timelines menu"))
    demo.click(ui.menu_item(page, "Machine Groups"))
    with demo.hidden():
        demo.wait(ui.row(page, "Engineers"))
        page.wait_for_timeout(500)
    demo.click(ui.row(page, "Engineers").get_by_role("button", name="Group actions"))
    demo.click(ui.menu_item(page, "View Activity"))
    with demo.hidden():
        demo.wait(dlg.get_by_text("Outage window for the coiler drive", exact=True))
        page.wait_for_timeout(400)
    demo.hover(dlg.get_by_role("heading", name="Activity for Engineers"), dwell_s=0.8)
    demo.hover(dlg.get_by_text("Outage window for the coiler drive", exact=True), dwell_s=0.8)
    with demo.keep():
        demo.hover(dlg.get_by_text("https://intranet.brightwater-steel.example/quality/lab-results", exact=True),
                   dwell_s=1.5)
