"""player / roles: the admin's Team Roles page: Player's built-in team roles View Member
(ViewTeam, ControlTeamVms) and Observer (ViewTeam, ViewView), side by side; then the admin
creates a custom team role, "Member with Downloads" (ViewTeam, ControlTeamVms and
DownloadVmFiles), the reviewer's example of a group that lets participants download files
from their VMs (Revision 3d).

The new role is saved on camera (Player saves each checkbox as it changes; dry runs create
it too). setup() deletes it first, through the seed helper, and so do the next scene's
setup and every seed run."""

from demo_videos import seeding


def row(page, permission):
    return page.locator("tr, mat-row", has=page.get_by_text(permission, exact=True))


def box(page, permission, role):
    """The checkbox of one permission in one role's column. Player orders the role columns
    by name after View Admin, so a new role isn't the last column: find it by its header."""
    heads = [" ".join(t.split()) for t in page.locator("tr").first.locator("th").all_inner_texts()]
    col = heads.index(role)
    return row(page, permission).locator("td").nth(col).get_by_role("checkbox")


#: What the built-in roles must allow before a take (the scene shows them). A take that
#: clicked the wrong column would change them; setup refuses to record over that.
BUILT_IN = {"View Member": {"ViewTeam", "ControlTeamVms"}, "Observer": {"ViewTeam", "ViewView"}}
NOT_IN = {"View Member": {"DownloadVmFiles", "ViewView"}, "Observer": {"ControlTeamVms", "DownloadVmFiles"}}


def check_built_in(vars):
    api = seeding.app(vars["stack"], "player", log=lambda m: None).api
    for r in api.get("/api/team-roles") or []:
        have = {p["name"] for p in r.get("permissions") or []}
        name = r.get("name")
        if name in BUILT_IN and (not BUILT_IN[name] <= have or NOT_IN[name] & have):
            raise RuntimeError(f"team role {name!r} has permissions {sorted(have)}: restore it before recording")


def delete_custom_role(vars):
    player = seeding.module("player")
    player.delete_custom_role(seeding.app(vars["stack"], "player", log=lambda m: None))
    return player.CUSTOM_ROLE_NAME


def setup(demo, vars):
    delete_custom_role(vars)
    check_built_in(vars)
    page = demo.page
    page.reload(wait_until="load")
    page.get_by_role("tab", name="Team Roles").click()
    demo.wait(page.get_by_text("ControlTeamVms", exact=True), timeout_s=30)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1000)


def run(demo, vars):
    page = demo.page

    demo.beat("table")
    demo.hover(page.get_by_role("tab", name="Team Roles"), dwell_s=0.5)
    demo.hover(page.get_by_text("View Member", exact=True), dwell_s=0.6)
    demo.hover(page.get_by_text("Observer", exact=True), dwell_s=0.6)

    demo.beat("member")
    demo.hover(box(page, "ViewTeam", "View Member"), dwell_s=0.6)
    demo.hover(box(page, "ControlTeamVms", "View Member"), dwell_s=0.8)
    demo.hover(row(page, "ControlTeamVms").get_by_text("ControlTeamVms", exact=True), dwell_s=0.5)

    demo.beat("observer")
    demo.hover(row(page, "ViewView").get_by_text("ViewView", exact=True), dwell_s=0.5)
    demo.hover(box(page, "ViewView", "Observer"), dwell_s=0.8)
    demo.hover(box(page, "ControlTeamVms", "Observer"), dwell_s=1.2)

    demo.beat("custom")
    role = seeding.module("player").CUSTOM_ROLE_NAME
    demo.click(page.locator('button[aria-label="Add"]').first)
    dialog = page.get_by_role("dialog")
    demo.wait(dialog.get_by_text("Create New Team Role?"))
    demo.type(dialog.get_by_role("textbox"), role)
    demo.click(dialog.get_by_role("button", name="Save"))
    header = page.locator("th").filter(has_text=role)
    demo.wait(header)
    demo.hover(header, dwell_s=0.8)

    demo.beat("example")
    for permission in ("ViewTeam", "ControlTeamVms", "DownloadVmFiles"):
        cb = box(page, permission, role)
        demo.click(cb)
        demo.wait(lambda b=cb: b.is_checked(), timeout_s=3)
    demo.hover(row(page, "DownloadVmFiles").get_by_text("DownloadVmFiles", exact=True), dwell_s=1.0)
    # The last sentence (separate deployments, the default View Member role) outlasts the
    # clicks: move from the new role's column to View Member's, so no still runs over 3 s
    # (qa.md, v2 reviewer fixes, V6).
    demo.hover(page.locator("th").filter(has_text=role).get_by_text(role), dwell_s=1.0)
    demo.hover(box(page, "ControlTeamVms", "View Member"), dwell_s=0.8)
    with demo.keep():
        demo.hover(page.locator("th").filter(has_text="View Member").get_by_text("View Member"), dwell_s=1.2)
