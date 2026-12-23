"""player / files: the admin uploads a one-page brief ("SOC Shift Brief.pdf", fictional
content, videos/player/assets/) to the seeded view, gives the SOC team access, and adds it
as an application on the SOC's tab bar. The participant scene then opens that tab.

Uploads are saved on camera (dry runs upload too). setup() deletes the file and its
application first, through the seed helper (as does every seed run); the facilitator
scene's setup deletes them after the participant has seen them. Player keeps view uploads
in scratch storage in some deployments (it may not survive an API restart), which a take
doesn't depend on: the file is uploaded fresh every time."""

import re
from pathlib import Path

from demo_videos import seeding

VIEW = "Brightwater Ransomware Exercise"
ASSET = Path(__file__).resolve().parent.parent / "assets"


def step(page, name):
    return page.locator("mat-step-header", has_text=name)


def file_panel(page, name):
    header = page.locator("mat-expansion-panel-header").filter(has_text=re.compile(rf"^\s*{re.escape(name)}\s*$"))
    return page.locator("mat-expansion-panel", has=header), header


def setup(demo, vars):
    player = seeding.module("player")
    player.delete_brief(seeding.app(vars["stack"], "player", log=lambda m: None))
    player.delete_custom_role(seeding.app(vars["stack"], "player", log=lambda m: None))
    page = demo.page
    page.reload(wait_until="load")
    demo.wait(page.get_by_role("button", name=VIEW, exact=True), timeout_s=30)
    page.wait_for_load_state("networkidle")
    # Player shows a red "At least one team must be selected" hint on a staged file until a
    # team is picked; the admin picks SOC right away, so keep that hint off camera.
    page.add_style_tag(content=".team-warning { visibility: hidden !important; }")
    page.wait_for_timeout(1000)


def run(demo, vars):
    page = demo.page
    brief = seeding.module("player").BRIEF_FILE

    demo.beat("upload")
    demo.click(page.get_by_role("button", name=VIEW, exact=True))
    demo.wait(page.get_by_text(f"Edit View: {VIEW}", exact=True))
    demo.click(step(page, "Files"))
    add = page.get_by_role("button", name="Add New File")
    demo.wait(add)
    with page.expect_file_chooser() as chooser:
        demo.click(add)
    chooser.value.set_files(str(ASSET / brief))
    staged, staged_header = file_panel(page, brief)
    demo.wait(staged.get_by_role("button", name="Upload File"))
    demo.hover(staged_header, dwell_s=0.6)
    demo.click(staged.get_by_role("combobox"))
    demo.click(page.get_by_role("option", name="SOC", exact=True))
    demo.key("Escape")
    demo.wait(lambda: "SOC" in staged.get_by_role("combobox").inner_text())
    demo.click(staged.get_by_role("button", name="Upload File"))

    demo.beat("app")
    panel, header = file_panel(page, brief)
    add_app = panel.get_by_role("button", name="Add as App")
    with demo.hidden():
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(500)
    if not add_app.is_visible():
        demo.click(header)
    demo.wait(add_app)
    demo.hover(panel.get_by_role("combobox"), dwell_s=0.8)
    demo.click(add_app)
    dialog = page.get_by_role("dialog")
    demo.wait(dialog.get_by_role("button", name="Add to Selected"))
    demo.hover(dialog.get_by_role("combobox"), dwell_s=0.8)
    demo.click(dialog.get_by_role("button", name="Add to Selected"))
    demo.wait(lambda: dialog.count() == 0)
    with demo.keep():
        demo.hover(header, dwell_s=1.0)
