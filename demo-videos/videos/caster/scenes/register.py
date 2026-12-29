"""caster / register: the plan of demo-vms > demo shows what registers the VMs in Player. The
planner clicks Plan (4 to add), and the output is scrolled up to the first
`crucible_player_virtual_machine` (the cmu-sei/crucible provider's resource): the VM's name,
the Player team it goes to (team_ids) and the Proxmox VM behind it (proxmox_vm_info). The plan
is only reviewed, never applied, so this scene creates no VM.

setup() resets demo-vms/demo as the run scene does (seed/caster.py reset_demo_vms: a Caster
destroy of anything left, the Proxmox backstop, a fresh workspace with no run history), and
the scene's `after:` call (reset_demo_vms again) takes the Planned run away when the take
ends. The run scene's helpers are copied below on purpose: importing scenes/run.py would put
a file outside this scene's fingerprint under its footage."""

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
#: The plan's first Player registration (Terraform lists the resources by address).
FIRST_REG = 'crucible_player_virtual_machine.vm["desktop"] will be created'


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
    """The expanded run's output (xterm.js, DOM renderer); see scenes/run.py."""
    return page.locator(".xterm-screen:visible").last


def rows(page):
    return page.locator(".xterm-rows:visible").last


def term_line(page, text):
    return rows(page).locator(":scope > div").filter(has_text=text).last


def first_line(page, text):
    """The first line in view with `text` (team_ids and proxmox_vm_info come once per VM)."""
    return rows(page).locator(":scope > div").filter(has_text=text).first


def point_at(demo, line, dwell_s):
    """Rest the pointer just after the end of a line of the output (not on its words)."""
    right = line.evaluate("r => Math.max(r.getBoundingClientRect().left,"
                          " ...Array.from(r.children, c => c.getBoundingClientRect().right))")
    box = line.bounding_box()
    with demo.keep():
        demo.move((int(right + 28), int(box["y"] + box["height"] / 2)))
        demo.pause(dwell_s)


RUN_STATES = r"Queued|Planning|Planned"


def status(page, text=RUN_STATES):
    return page.locator(".mat-mdc-cell:visible").filter(has_text=re.compile(rf"^\s*({text})\s*$")).first


def scroll_up_to(demo, page, text, jump, step, max_steps=60):
    """Scroll the run output up until the line with `text` shows: `jump` wheel clicks at once
    (short of it; a click moves about three lines), then `step` at a time, so the line stops
    near the top with what follows it in view."""
    if term_line(page, text).count() == 0:
        demo.scroll(terminal(page), ticks=-jump)
    for _ in range(max_steps):
        if term_line(page, text).count() > 0:
            return
        demo.scroll(terminal(page), ticks=-step)
    raise RuntimeError(f"scrolled the run output and never saw {text!r}")


def wait_on_camera(demo, page, done, timeout_s, targets):
    """Keep the pointer moving while the plan runs (a timelapse beat), until `done()`."""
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
    apply = page.get_by_role("button", name="Apply", exact=True)

    demo.beat("open")
    demo.hover(tree.directory(page, DIR), dwell_s=0.6)
    demo.click(tree.link(page, WORKSPACE))
    with demo.hidden():
        demo.wait(plan)
    demo.hover(page.get_by_text(re.compile(rf"{DIR}\s*>\s*{WORKSPACE}")).last, dwell_s=0.8)  # breadcrumb
    demo.hover(tree.section(page, "FILES"), dwell_s=0.7)
    demo.hover(plan, dwell_s=0.5)

    demo.beat("plan")
    demo.click(plan, submits=True)
    if not demo.dry_run:
        demo.wait(terminal(page), timeout_s=3)
        wait_on_camera(demo, page, lambda: apply.is_visible() and term_line(page, "Plan:").count() > 0,
                       PLAN_TIMEOUT_S, [terminal(page), status(page)])
        point_at(demo, term_line(page, "Plan:"), dwell_s=1.0)  # "4 to add"
        # up through the output to the first Player registration (about 270 lines up: 91 wheel clicks in a take)
        scroll_up_to(demo, page, FIRST_REG, jump=88, step=1)

    demo.beat("registration")
    if not demo.dry_run:
        point_at(demo, term_line(page, FIRST_REG), dwell_s=0.9)
        point_at(demo, term_line(page, '"bw-demo-desktop"'), dwell_s=0.9)
        point_at(demo, first_line(page, "team_ids"), dwell_s=1.0)
        point_at(demo, first_line(page, "proxmox_vm_info"), dwell_s=0.8)
        point_at(demo, term_line(page, '"12101"'), dwell_s=1.0)
        point_at(demo, term_line(page, 'crucible_player_virtual_machine.vm["server"] will be created'),
                 dwell_s=0.9)
    else:
        demo.hover(plan, dwell_s=0.5)

    demo.beat("apply")
    if not demo.dry_run:
        demo.hover(apply, dwell_s=1.2)
        with demo.keep():  # rest beside the button (not applied: this scene builds nothing)
            box = apply.bounding_box()
            demo.move((int(box["x"] - 50), int(box["y"] + box["height"] / 2)))
            demo.pause(1.0)
    else:
        demo.hover(plan, dwell_s=0.5)
