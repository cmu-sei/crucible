"""caster / player: the result in Player. soc-1 (SOC Analyst 1) opens the view "Brightwater
Ransomware Exercise" on team SOC and its Virtual Machines tab, which lists the two VMs Caster
deployed and registered for that team: pl-demo-desktop and pl-demo-server (seed/player_vms.py,
the "player-vms" directory of Caster's "Proxmox demo" project, the same demo-vms files with
the SOC team's id). Reads only: no console is opened and nothing changes.

The VMs come from the `player_vms` seed (`demo-videos seed --app player_vms`, or the Player
video's seed stage), not from this video's seed, so
the list is pointed at only once it shows both (a wait in a hidden span). The scene's app is
caster (video.yaml says why); setup() signs soc-1 in to Player itself."""

from demo_videos.login import keycloak_login

VMS = ("pl-demo-desktop", "pl-demo-server")


#: The stack config (vars["stack"]), set by setup() and run(): frame_sel() finds apps by their URLs.
_stack = None


def frame_sel(app):
    """The selector of the iframe that shows `app` (its base_url in the stack config)."""
    return _stack.frame_selector(app)


def tab(page, name):
    return page.locator("mat-sidenav, .mat-drawer").first.get_by_text(name, exact=True)


def vm_frame(page):
    return page.frame_locator(frame_sel("vm"))


def point_at(demo, loc, dwell_s=0.8):
    """Rest the pointer on an element inside the VM tab's iframe. The recorder's hit test runs
    in the top page, so iframe content is reached by coordinates (move, not hover)."""
    box = loc.bounding_box()
    demo.move((box["x"] + box["width"] / 2, box["y"] + min(box["height"] / 2, 40)))
    with demo.keep():
        demo.pause(dwell_s)


PLAYER_USER = "soc-1"
VIEW_PATH = "/view/4f3d8904-e23d-5c64-8c5d-1548d86c009e"  # Brightwater Ransomware Exercise


def setup(demo, vars):
    global _stack
    _stack = vars["stack"]
    """Off camera: sign soc-1 in to Player (the scene's app is caster, see video.yaml) and open
    the view, which starts on its Gallery tab."""
    page = demo.page
    stack = vars["stack"]
    # The recorder opened Caster's "/" signed out (no `login:`), and the Caster UI starts its
    # own OIDC redirect to Keycloak (client caster.ui) a moment after "load". Navigating to
    # Player before that redirect lands gets interrupted by it (a failure seen in practice),
    # so wait for the Keycloak page first; from there nothing else is pending.
    try:
        page.wait_for_url(lambda u: "/protocol/openid-connect/" in u or "/login-actions/" in u,
                          timeout=30000)
        page.wait_for_load_state("load")
    except Exception:
        pass  # no redirect (Caster already signed in): nothing to wait for
    keycloak_login(page, stack, "player", PLAYER_USER)
    page.goto(stack.start_url("player", VIEW_PATH), wait_until="load")
    demo.wait(page.locator(frame_sel("gallery")), timeout_s=30)
    page.frame_locator(frame_sel("gallery")).get_by_text("View", exact=True).first.wait_for(timeout=30000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def run(demo, vars):
    global _stack
    _stack = vars["stack"]
    page = demo.page

    demo.beat("open")
    demo.hover(page.get_by_text("Brightwater Ransomware Exercise", exact=True).first, dwell_s=0.9)  # the view
    demo.hover(page.locator("mat-toolbar .team-name"), dwell_s=1.0)  # Team: SOC
    demo.hover(page.get_by_text("SOC Analyst 1", exact=True).first, dwell_s=0.8)  # who's signed in
    demo.hover(tab(page, "Virtual Machines"), dwell_s=0.5)
    demo.click(tab(page, "Virtual Machines"))
    with demo.hidden():
        vms = vm_frame(page)
        for name in VMS:
            vms.get_by_text(name, exact=True).wait_for(timeout=30000)
        page.wait_for_timeout(800)

    demo.beat("vms")
    vms = vm_frame(page)
    point_at(demo, vms.get_by_text("Virtual Machines", exact=True).first, 0.7)
    point_at(demo, vms.get_by_text(VMS[0], exact=True), 1.0)
    point_at(demo, vms.get_by_text(VMS[1], exact=True), 1.0)
    point_at(demo, vms.get_by_text("2 of 2", exact=False).first, 0.8)
    with demo.keep():  # rest beside the desktop (a console opens on a click; not opened here)
        point_at(demo, vms.get_by_text(VMS[0], exact=True), 1.2)
