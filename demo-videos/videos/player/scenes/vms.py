"""player / vms: soc-1 opens the SOC's Virtual Machines tab, which lists the team's two real
VMs on Proxmox (`pl-demo-desktop`, Ubuntu Desktop, VMID 12201, and `pl-demo-server`, 12202,
deployed and registered on SOC by seed/player_vms.py through Caster), opens the desktop's
console in the browser (Player VM's console app, through the deployment's console proxy),
and points at the console's buttons.

GNOME blanks the desktop's screen when nobody has used it for a while, and a console shows
black until the pointer moves. So after the console opens, the pointer moves over the screen
inside `demo.hidden()` until the console's canvas is no longer black (a screenshot of it,
checked off camera); the viewer never sees the black screen.

Reads only, apart from setup(): the participant scene before this one shows the SOC's tab
"SOC Shift Brief.pdf" (made by the files scene), so setup() puts that file and its tab back
through Player's API when they're missing (a recut records this scene alone after a seed
reset), the same objects the admin's "Upload File" and "Add as App" make. The facilitator
scene's setup deletes them again (seed/player.py `delete_brief`).

The VM list and the console are in iframes (the VM app, and the console app inside it). The
recorder's hit test runs in the top page, so iframe content is reached by coordinates (move,
and a real click at the element's centre)."""

import json
import urllib.request
import uuid
from pathlib import Path

from demo_videos import seeding

ASSET = Path(__file__).resolve().parent.parent / "assets"
VIEW_URL = "/view/4f3d8904-e23d-5c64-8c5d-1548d86c009e"
DESKTOP = "pl-demo-desktop"
SERVER = "pl-demo-server"
#: A PNG of an all-black console canvas is a few KB; a woken GNOME greeter is far larger.
AWAKE_PNG_BYTES = 20_000


#: The stack config (vars["stack"]), set by setup() and run(): frame_sel() finds apps by their URLs.
_stack = None


def frame_sel(app):
    """The selector of the iframe that shows `app` (its base_url in the stack config)."""
    return _stack.frame_selector(app)


def tab(page, name):
    return page.locator("mat-sidenav, .mat-drawer").first.get_by_text(name, exact=True)


def vm_frame(page):
    return page.frame_locator(frame_sel("vm"))


def console_frame(page):
    return vm_frame(page).frame_locator(frame_sel("console"))


def centre(loc):
    box = loc.bounding_box()
    return int(box["x"] + box["width"] / 2), int(box["y"] + box["height"] / 2)


def point_at(demo, loc, dwell_s=0.8):
    """Rest the pointer on an element inside an iframe (by coordinates: move, not hover)."""
    demo.move(centre(loc))
    with demo.keep():
        demo.pause(dwell_s)


def click_at(demo, loc, what):
    """A real click on an element inside an iframe: move to its centre, then press there.
    Logged as a click, like demo.click (which hit-tests in the top page only)."""
    demo.move(centre(loc))
    demo.pause(0.3)
    with demo._action("click", {"target": what, "submits": False, "skipped": False,
                                "button": "left", "double": False}):
        demo.xdo.click(1)


# -- setup: the shift brief's tab, as the files scene leaves it ------------------------------

def _upload(s, player, team_id):
    """POST /api/files (multipart, as Player's admin page sends it): the brief for the SOC."""
    name = player.BRIEF_FILE
    boundary = uuid.uuid4().hex
    parts = []
    for key, value in (("viewId", player.VIEW_ID), ("teamIds", team_id)):
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode())
    parts.append((f'--{boundary}\r\nContent-Disposition: form-data; name="ToUpload"; filename="{name}"\r\n'
                  "Content-Type: application/pdf\r\n\r\n").encode() + (ASSET / name).read_bytes() + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    req = urllib.request.Request(s.api.url("/api/files"), data=b"".join(parts), method="POST", headers={
        "Authorization": f"Bearer {s.api._token()}", "Accept": "application/json",
        "Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        files = json.loads(r.read() or b"[]")
    return next(f for f in files if f.get("name") == name)


def ensure_brief(stack):
    """The brief's file, its application and its SOC tab, unless they're already there."""
    player = seeding.module("player")
    s = seeding.app(stack, "player", log=lambda m: None)
    team_id = player.team_id("soc")
    name = player.BRIEF_FILE
    apps = [a for a in s.api.get(f"/api/views/{player.VIEW_ID}/applications") or [] if a.get("name") == name]
    tabs = s.api.get(f"/api/teams/{team_id}/application-instances") or []
    if len(apps) == 1 and any(str(t.get("applicationId")) == str(apps[0]["id"]) for t in tabs):
        return
    player.delete_brief(s)
    f = _upload(s, player, team_id)
    base = s.ui_url("player")
    app = s.api.post(f"/api/views/{player.VIEW_ID}/applications", {
        "name": name, "url": f"{base}/file?id={f['id']}&name={name}", "embeddable": True,
        "loadInBackground": False, "viewId": player.VIEW_ID, "icon": "/assets/img/SP_Icon_Intel.png"})
    tabs = s.api.get(f"/api/teams/{team_id}/application-instances") or []
    s.api.post(f"/api/teams/{team_id}/application-instances",
               {"teamId": team_id, "applicationId": app["id"], "displayOrder": len(tabs)})


def setup(demo, vars):
    global _stack
    _stack = vars["stack"]
    ensure_brief(vars["stack"])
    page = demo.page
    page.reload(wait_until="load")
    demo.wait(tab(page, "SOC Shift Brief.pdf"), timeout_s=30)
    demo.wait(page.locator(frame_sel("gallery")), timeout_s=30)
    page.frame_locator(frame_sel("gallery")).get_by_text("View", exact=True).first.wait_for(timeout=30000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def console_awake(page):
    """True when the console's canvas shows a picture (not GNOME's blank screen)."""
    canvas = console_frame(page).locator("canvas").first
    try:
        return len(canvas.screenshot(timeout=5000)) > AWAKE_PNG_BYTES
    except Exception:  # noqa: BLE001: not drawn yet
        return False


def run(demo, vars):
    global _stack
    _stack = vars["stack"]
    page = demo.page

    demo.beat("list")
    demo.click(tab(page, "Virtual Machines"))
    vms = vm_frame(page)
    with demo.hidden():  # the VM app loads the team's machines
        demo.wait(page.locator(frame_sel("vm")), timeout_s=30)
        vms.get_by_text(SERVER, exact=True).wait_for(timeout=60000)
        page.wait_for_timeout(1000)
    point_at(demo, vms.get_by_text("Virtual Machines", exact=True).first, 0.8)
    point_at(demo, vms.get_by_text(DESKTOP, exact=True), 1.0)
    point_at(demo, vms.get_by_text(SERVER, exact=True), 1.0)
    point_at(demo, vms.locator(".mat-mdc-paginator-range-label, .mat-paginator-range-label").first, 0.8)

    demo.beat("console")
    desktop = vms.get_by_text(DESKTOP, exact=True)
    click_at(demo, desktop, f"VM list: {DESKTOP}")
    with demo.hidden():
        # The console opens in a tab of the VM app. Wake the screen: move over the canvas
        # until it shows the desktop.
        console_frame(page).locator("canvas").first.wait_for(timeout=60000)
        page.wait_for_timeout(2000)
        box = page.locator(frame_sel("vm")).bounding_box()
        cx, cy = int(box["x"] + box["width"] * 0.5), int(box["y"] + box["height"] * 0.55)
        for i in range(30):
            demo.move((cx + (40 if i % 2 else -40), cy + (20 if i % 2 else -20)))
            page.wait_for_timeout(1000)
            if console_awake(page):
                break
        else:
            if not demo.dry_run:
                raise RuntimeError("the console stayed black after 30 s of mouse moves")
        # No tooltips on camera (the recorder's NO_TOOLTIPS_JS covers the top page only):
        # the console's buttons have Material tooltips.
        for f in page.frames:
            if f.url.startswith(_stack.app("vm").vars.get("console_url", "").rstrip("/") + "/") or "//console." in f.url:
                f.add_style_tag(content=".mat-mdc-tooltip, .mdc-tooltip, .mat-tooltip, "
                                        ".mat-mdc-tooltip-panel { display: none !important; }")
        page.wait_for_timeout(1500)
    cons = console_frame(page)
    # The new tab, with the machine's name, then the console itself (held time: qa, V6).
    tab_box = page.locator(frame_sel("vm")).bounding_box()
    point_at(demo, cons.get_by_text(DESKTOP, exact=True).first, 1.0)
    demo.move((int(tab_box["x"] + tab_box["width"] * 0.42), int(tab_box["y"] + 25)))
    with demo.keep():
        demo.pause(1.0)
    demo.move((cx + 60, cy - 40))
    with demo.keep():
        demo.pause(0.8)

    demo.beat("desktop")
    # Over the greeter: the user icon, the top bar, the Ubuntu logo near the bottom.
    with demo.keep():
        demo.move((cx, int(box["y"] + box["height"] * 0.42)))
        demo.pause(1.0)
        demo.move((cx + 200, int(box["y"] + box["height"] * 0.18)))
        demo.pause(0.8)
        demo.move((cx - 20, int(box["y"] + box["height"] * 0.85)))
        demo.pause(1.0)
        demo.move((cx - 120, int(box["y"] + box["height"] * 0.62)))
        demo.pause(0.8)

    demo.beat("tools")
    point_at(demo, cons.get_by_text("Paste", exact=False).first, 0.9)
    point_at(demo, cons.get_by_text("Ctrl-Alt-Del", exact=False).first, 0.9)
    point_at(demo, vms.get_by_text("VM List", exact=True).first, 0.9)
    with demo.keep():
        demo.move((cx + 40, cy))
        demo.pause(0.8)
