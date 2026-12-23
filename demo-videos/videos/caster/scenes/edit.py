"""caster / edit: the planner switches workstations.tf to editing (which locks it), gives
the workstations 8192 MB of memory instead of 4096, saves, and opens the file's versions.

Saves data, so setup() recreates the file as seeded (unlocked, a single version) through
the seed helper, then opens it off camera."""

import importlib.util
from pathlib import Path

from demo_videos import seeding

_spec = importlib.util.spec_from_file_location("caster_tree", Path(__file__).with_name("_tree.py"))
tree = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tree)

OLD, NEW = "dedicated = 4096", "8192"


def setup(demo, vars):
    caster = seeding.module("caster")
    caster.fresh_file(seeding.app(vars["stack"], "caster", log=lambda m: None), "workstations.tf")
    page = demo.page
    page.reload(wait_until="load")
    tree.open_tree(page, team_files=True)
    tree.link(page, "workstations.tf").click()
    tree.editor_line(page, OLD).wait_for()
    tree.settle(page)


def run(demo, vars):
    page = demo.page
    line = lambda text: tree.editor_line(page, text)  # noqa: E731
    edit = page.get_by_role("button", name="Edit this file")
    save = page.get_by_role("button", name="Save Changes")

    demo.beat("edit")
    demo.hover(line("memory {"), dwell_s=0.5)
    demo.hover(line(OLD), dwell_s=0.6)
    demo.click(edit)
    demo.hover(page.get_by_role("button", name="Administratively Lock File"), dwell_s=0.6)
    demo.hover(line("# Team workstations"), dwell_s=0.6)

    demo.beat("save")
    demo.click(line(OLD))
    demo.key("End")
    demo.key("ctrl+shift+Left")  # select 4096
    demo.type(None, NEW)
    demo.click(save, submits=True)
    if not demo.dry_run:
        demo.wait(lambda: save.is_disabled())
    demo.hover(line("dedicated = 8192"), dwell_s=0.6)
    demo.hover(line("memory {"), dwell_s=0.6)
    demo.hover(line("dedicated = 8192"), dwell_s=0.6)

    demo.beat("versions")
    demo.click(page.get_by_role("button", name="Show the file versions"))
    demo.wait(page.get_by_text("FILE VERSIONS", exact=True))
    if not demo.dry_run:
        mine = page.get_by_text("by Exercise Planner", exact=False).first
        demo.wait(mine)
        demo.hover(mine, dwell_s=0.6)
    with demo.keep():
        demo.hover(page.get_by_role("button", name="Revert").first, dwell_s=1.0)
