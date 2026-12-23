"""caster / project: the planner opens the Brightwater Exercise Network project, unfolds the
top directory and reads its shared files: providers.tf, range.tf and variables.tf
(read-only, nothing is saved).

Read-only, but it shows the seeded files, so setup() puts them back (an earlier take of the
edit scene leaves workstations.tf edited)."""

import importlib.util
from pathlib import Path

from demo_videos import seeding

_spec = importlib.util.spec_from_file_location("caster_tree", Path(__file__).with_name("_tree.py"))
tree = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tree)


def setup(demo, vars):
    caster = seeding.module("caster")
    caster.seed(seeding.app(vars["stack"], "caster", log=lambda m: None))
    page = demo.page
    page.reload(wait_until="load")
    tree.directory(page, tree.ROOT).wait_for()
    tree.settle(page)


def run(demo, vars):
    page = demo.page
    line = lambda text: tree.editor_line(page, text)  # noqa: E731

    demo.beat("open")
    demo.hover(page.locator("mat-toolbar").get_by_text("Brightwater Exercise Network", exact=True), dwell_s=0.8)
    demo.hover(page.get_by_text("Exercise Planner", exact=True), dwell_s=0.6)  # "signed in as"
    demo.click(tree.directory(page, tree.ROOT))
    demo.wait(tree.section(page, "FILES", "first"))
    demo.hover(tree.section(page, "FILES", "first"), dwell_s=0.5)
    demo.hover(tree.section(page, "DIRECTORIES", "first"), dwell_s=0.5)

    demo.beat("providers")
    demo.click(tree.section(page, "FILES", "first"))
    demo.wait(tree.link(page, "providers.tf"))
    demo.hover(tree.link(page, "range.tf"), dwell_s=0.3)
    demo.click(tree.link(page, "providers.tf"))
    with demo.hidden():  # the editor loads the file
        demo.wait(line("required_providers"))
    demo.hover(line("required_providers"), dwell_s=0.5)
    demo.hover(line('"bpg/proxmox"'), dwell_s=0.8)
    demo.hover(line('"cmu-sei/crucible"'), dwell_s=0.8)
    demo.hover(line('provider "proxmox"'), dwell_s=0.6)
    demo.hover(line('provider "crucible"'), dwell_s=0.6)
    demo.hover(line("PROXMOX_VE_ENDPOINT"), dwell_s=0.8)
    demo.hover(line("client_scopes"), dwell_s=0.7)
    demo.hover(line("PROXMOX_VE_ENDPOINT"), dwell_s=0.6)

    demo.beat("range")
    demo.click(tree.link(page, "range.tf"))
    with demo.hidden():
        demo.wait(line("node_name"))
    demo.hover(line("node_name"), dwell_s=0.6)
    demo.hover(line("datastore"), dwell_s=0.6)
    demo.hover(line("templates = {"), dwell_s=0.5)
    demo.hover(line("desktop = 9001"), dwell_s=0.6)
    demo.hover(line("server  = 9002"), dwell_s=0.5)

    demo.beat("variables")
    demo.click(tree.link(page, "variables.tf"))
    with demo.hidden():
        demo.wait(line('variable "team_name"'))
    demo.hover(line('variable "team_name"'), dwell_s=0.6)
    demo.hover(line('variable "team_number"'), dwell_s=0.6)
    demo.hover(line('variable "player_team_id"'), dwell_s=0.6)
    demo.hover(line('variable "workstation_count"'), dwell_s=0.6)
    with demo.keep():
        # rest beside the block, not on the line being read
        demo.hover(line("default     = 3"), dwell_s=1.0)
