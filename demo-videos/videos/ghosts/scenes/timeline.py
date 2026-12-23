"""ghosts / timeline: the Timelines list, then the editor of "Engineering workday": its
handlers folded to their headers (application and UTC hours), then the Ssh handler opened
to its two events.

Read-only (the editor is left without saving), so setup() only waits for the list."""

import importlib.util
import re
from pathlib import Path

_spec = importlib.util.spec_from_file_location("ghosts_common", Path(__file__).with_name("_common.py"))
ui = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ui)


TIMELINE = "Engineering workday"


def panel_header(page, handler):
    return page.locator("mat-expansion-panel-header").filter(has_text=f"{handler} · Step")


def setup(demo, vars):
    page = demo.page
    demo.wait(page.locator("tr.mat-mdc-row").filter(has_text=TIMELINE), timeout_s=30)
    ui.settle(page)


def run(demo, vars):
    page = demo.page
    row = page.locator("tr.mat-mdc-row").filter(has_text=TIMELINE)

    demo.beat("list")
    demo.hover(page.get_by_role("heading", name="Timelines", exact=True), dwell_s=0.8)
    demo.hover(page.get_by_text("Control room shift", exact=True), dwell_s=0.8)
    demo.hover(page.get_by_text("Mill office workday", exact=True), dwell_s=0.8)
    demo.hover(page.locator("tr.mat-mdc-row").filter(has_text="Mill office workday")
               .get_by_text(re.compile(r"^\s*4 handler\(s\)\s*$", re.I)), dwell_s=0.8)
    demo.hover(page.get_by_text(TIMELINE, exact=True), dwell_s=0.6)
    # the handler count, not the Handler flow cell: hovering that pops a tooltip that
    # prints its line breaks as a literal "\n"
    demo.hover(row.get_by_text(re.compile(r"^\s*4 handler\(s\)\s*$", re.I)), dwell_s=1.2)
    demo.hover(page.get_by_role("columnheader", name="Handler flow", exact=True), dwell_s=1.2)
    demo.hover(row.get_by_role("button", name="Timeline actions"), dwell_s=0.8)

    demo.beat("handlers")
    demo.click(row.get_by_role("button", name="Timeline actions"))
    demo.click(ui.menu_item(page, "Edit"))
    with demo.hidden():  # the editor loads the timeline
        demo.wait(panel_header(page, "Ssh"))
        page.wait_for_timeout(600)
    demo.click(panel_header(page, "BrowserChrome"))  # fold the first handler: four headers in view
    demo.wait(lambda: page.locator("mat-expansion-panel.mat-expanded").count() == 0)
    for handler in ("BrowserChrome", "Outlook", "Word", "Ssh"):
        demo.hover(panel_header(page, handler).get_by_text(handler, exact=False), dwell_s=0.5)
    demo.hover(panel_header(page, "Ssh").get_by_text("12:00:00", exact=False), dwell_s=1.0)

    demo.beat("events")
    demo.click(panel_header(page, "Ssh"))
    ssh = page.locator("mat-expansion-panel").filter(has=panel_header(page, "Ssh"))
    first = ssh.locator("input[formcontrolname=commandArgsText]").first
    demo.wait(first)
    delay1 = ssh.locator("input[formcontrolname=delayAfter]").first
    demo.scroll(to=delay1)
    demo.hover(ssh.get_by_text("Event 1", exact=True), dwell_s=0.6)
    demo.hover(first, dwell_s=1.2)
    demo.hover(delay1, dwell_s=0.8)
    second = ssh.locator("input[formcontrolname=commandArgsText]").nth(1)
    delay2 = ssh.locator("input[formcontrolname=delayAfter]").nth(1)
    demo.scroll(to=delay2)
    with demo.keep():
        demo.hover(second, dwell_s=1.2)
        demo.hover(delay2, dwell_s=1.0)
