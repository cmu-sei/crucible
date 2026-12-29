"""caster / run: a real deploy. The planner opens demo-vms > demo, clicks Plan, the plan lists
the two VMs (2 to add), then Apply: Proxmox clones and starts a desktop and a server VM, and
the scene ends on the finished run ("Apply complete! Resources: 2 added"). Destroy is only
pointed at.

Changes state: it creates two VMs on the project's Proxmox. setup() resets demo-vms/demo
(seed/caster.py reset_demo_vms: a Caster destroy of anything a previous take built, the
Proxmox backstop, and a fresh workspace with no run history), and the scene's `after:` call
(destroy_demo_vms) destroys the VMs off camera when the take ends, pass or fail. Plan takes
about 2 s and apply about 8 s; both waits are on camera in timelapse beats."""

import importlib.util
import re
import time
from pathlib import Path

from demo_videos import seeding

_spec = importlib.util.spec_from_file_location("caster_tree", Path(__file__).with_name("_tree.py"))
tree = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tree)

DIR = "demo-vms"
WORKSPACE = "demo"
PLAN_TIMEOUT_S = 120
APPLY_TIMEOUT_S = 300


def setup(demo, vars):
    caster = seeding.module("caster")
    s = seeding.app(vars["stack"], "caster", log=lambda m: None)
    caster.seed(s)
    caster.reset_demo_vms(s)
    page = demo.page
    page.reload(wait_until="load")
    tree.directory(page, DIR).click()
    tree.section(page, "WORKSPACES").click()
    tree.link(page, WORKSPACE).wait_for()
    tree.settle(page)


def terminal(page):
    """The expanded run's output (an xterm with the DOM renderer). Its rows have
    pointer-events: none under .xterm-screen, so the pointer targets the screen, and a line is
    pointed at by position (point_at)."""
    return page.locator(".xterm-screen:visible").last


def rows(page):
    return page.locator(".xterm-rows:visible").last


def term_line(page, text):
    return rows(page).locator(":scope > div").filter(has_text=text).last


def point_at(demo, line, dwell_s):
    """Rest the pointer just after the end of a line of the output (not on its words)."""
    right = line.evaluate("r => Math.max(r.getBoundingClientRect().left,"
                          " ...Array.from(r.children, c => c.getBoundingClientRect().right))")
    box = line.bounding_box()
    with demo.keep():
        demo.move((int(right + 28), int(box["y"] + box["height"] / 2)))
        demo.pause(dwell_s)


RUN_STATES = r"Queued|Planning|Planned|ApplyQueued|Applying|Applied"


def status(page, text=RUN_STATES):
    """The run row's status cell (Queued, Planning, Planned, Applying, Applied)."""
    return page.locator(".mat-mdc-cell:visible").filter(has_text=re.compile(rf"^\s*({text})\s*$")).first


def scroll_up_to(demo, page, text, jump, step, max_steps=40):
    """Scroll the run output up until the line with `text` shows: `jump` wheel clicks at once
    (short of it; a click moves about three lines), then `step` at a time. Going up in small
    steps stops with the line near the top, so the lines above it (Terraform's init notes)
    stay out of view. (xterm.js has no scrollTop to measure, hence ticks=.)"""
    if term_line(page, text).count() == 0:
        demo.scroll(terminal(page), ticks=-jump)
    for _ in range(max_steps):
        if term_line(page, text).count() > 0:
            return
        demo.scroll(terminal(page), ticks=-step)
    raise RuntimeError(f"scrolled the run output and never saw {text!r}")


def wait_on_camera(demo, page, done, timeout_s, targets):
    """Keep the pointer moving over `targets` while a run works, until `done()` (the beat is a
    timelapse beat, so this footage plays fast). A wait over 3 s would fail the take."""
    deadline = time.monotonic() + timeout_s
    i = 0
    while not done():
        if time.monotonic() > deadline:
            raise RuntimeError(f"the run didn't finish within {timeout_s} s")
        demo.hover(targets[i % len(targets)], dwell_s=0.8)
        i += 1


def run(demo, vars):
    page = demo.page
    plan = page.get_by_role("button", name="Plan", exact=True)
    # the Destroy beside Plan (the tree's workspace menu has another)
    destroy = plan.locator("xpath=following::button[normalize-space()='Destroy'][1]")
    apply = page.get_by_role("button", name="Apply", exact=True)

    demo.beat("workspace")
    demo.hover(tree.directory(page, DIR), dwell_s=0.6)
    demo.click(tree.link(page, WORKSPACE))
    with demo.hidden():
        demo.wait(plan)
    demo.hover(page.get_by_text(re.compile(rf"{DIR}\s*>\s*{WORKSPACE}")).last, dwell_s=0.8)  # breadcrumb
    demo.hover(tree.section(page, "FILES"), dwell_s=0.7)  # "this small directory": two files
    demo.hover(tree.link(page, WORKSPACE), dwell_s=0.5)
    demo.hover(plan, dwell_s=0.5)

    demo.beat("plan")
    demo.click(plan, submits=True)
    if not demo.dry_run:
        demo.wait(terminal(page), timeout_s=3)
        wait_on_camera(demo, page, lambda: apply.is_visible() and term_line(page, "Plan:").count() > 0,
                       PLAN_TIMEOUT_S, [terminal(page), status(page)])
        point_at(demo, term_line(page, "Plan:"), dwell_s=0.8)  # "2 to add"
        # up through the output to each VM's name (a timelapse beat)
        scroll_up_to(demo, page, '"bw-demo-server"', jump=27, step=1)
        point_at(demo, term_line(page, '"bw-demo-server"'), dwell_s=0.8)
        scroll_up_to(demo, page, '"bw-demo-desktop"', jump=39, step=1)
        point_at(demo, term_line(page, '"bw-demo-desktop"'), dwell_s=0.8)
        demo.hover(apply, dwell_s=0.6)

    demo.beat("apply")
    demo.click(apply, submits=True)
    if not demo.dry_run:
        wait_on_camera(demo, page, lambda: term_line(page, "Apply complete").count() > 0, APPLY_TIMEOUT_S,
                       [terminal(page), status(page)])

    demo.beat("done")
    if not demo.dry_run:
        point_at(demo, term_line(page, 'vm["server"]: Creation complete'), dwell_s=0.7)
        point_at(demo, term_line(page, 'vm["desktop"]: Creation complete'), dwell_s=0.7)
        point_at(demo, term_line(page, "Apply complete"), dwell_s=1.0)
        demo.hover(status(page, "Applied"), dwell_s=0.8)
        demo.hover(page.get_by_text("Exercise Planner", exact=True).last, dwell_s=0.6)  # who started it
        demo.hover(page.locator(".mat-mdc-cell:visible").filter(has_text=re.compile(r"^\s*\d{4}-\d\d-\d\dT")).first,
                   dwell_s=0.6)  # and when
        # rest on the breadcrumb, not on a sortable header (it shows a sort arrow on hover)
        demo.hover(page.get_by_text(re.compile(rf"{DIR}\s*>\s*{WORKSPACE}")).last, dwell_s=0.6)

    demo.beat("destroy")
    demo.hover(destroy, dwell_s=0.8)
    with demo.keep():  # rest beside the button
        box = destroy.bounding_box()
        demo.move((int(box["x"] + box["width"] + 60), int(box["y"] + box["height"] / 2)))
        demo.pause(1.2)
