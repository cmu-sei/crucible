"""caster / workspaces: team-network's three team workspaces, the SOC's and Plant OT's
variables files (team.auto.tfvars, a workspace file), and Add Workspace.

Read-only; setup() puts the seeded files back and unfolds the tree to team-network."""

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
    tree.open_tree(page)
    tree.settle(page)


def run(demo, vars):
    page = demo.page

    demo.beat("list")
    demo.click(tree.section(page, "WORKSPACES"))
    demo.wait(tree.link(page, "soc"))
    demo.hover(tree.link(page, "soc"), dwell_s=0.7)
    demo.hover(tree.link(page, "plant-ot"), dwell_s=0.7)
    demo.hover(tree.link(page, "incident-command"), dwell_s=0.7)
    demo.hover(tree.directory(page, tree.TEAM), dwell_s=0.6)  # "same files"
    demo.hover(tree.section(page, "FILES"), dwell_s=0.6)
    demo.hover(tree.section(page, "WORKSPACES"), dwell_s=0.5)
    demo.hover(tree.link(page, "plant-ot"), dwell_s=0.6)
    demo.hover(tree.link(page, "incident-command"), dwell_s=0.6)
    demo.hover(tree.chevron(tree.workspace_header(page, "soc")), dwell_s=0.4)

    demo.beat("vars")
    demo.click(tree.chevron(tree.workspace_header(page, "soc")))
    demo.wait(tree.link(page, "team.auto.tfvars"))
    demo.click(tree.link(page, "team.auto.tfvars"))
    with demo.hidden():
        demo.wait(tree.editor_line(page, "workstation_count"))
    demo.hover(tree.editor_line(page, "team_name"), dwell_s=0.5)
    demo.hover(tree.editor_line(page, "team_number"), dwell_s=0.7)
    demo.hover(tree.editor_line(page, "player_team_id"), dwell_s=0.6)
    demo.hover(tree.editor_line(page, "workstation_count"), dwell_s=0.7)
    demo.hover(tree.editor_line(page, "team_number"), dwell_s=0.6)
    demo.hover(tree.editor_line(page, "player_team_id"), dwell_s=0.6)

    demo.beat("compare")
    demo.click(tree.chevron(tree.workspace_header(page, "plant-ot")))
    files = tree.link(page, "team.auto.tfvars")
    demo.wait(lambda: files.count() == 2)
    demo.click(files.first)  # plant-ot comes before soc in the list
    with demo.hidden():
        demo.wait(tree.editor_line(page, "plant-ot"))
    demo.hover(tree.editor_line(page, "team_number"), dwell_s=0.7)
    demo.hover(tree.editor_line(page, "workstation_count"), dwell_s=0.8)
    demo.hover(tree.editor_line(page, "team_name"), dwell_s=0.6)
    demo.hover(tree.editor_line(page, "team_number"), dwell_s=0.6)
    demo.hover(tree.editor_line(page, "workstation_count"), dwell_s=0.6)

    demo.beat("add")
    with demo.keep():
        demo.hover(page.locator("a:visible", has_text="Add Workspace").first, dwell_s=0.8)
        demo.hover(page.locator("a:visible", has_text="Add Workspace File").first, dwell_s=1.0)
