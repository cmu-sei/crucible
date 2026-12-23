"""alloy / launch: SOC Analyst 1 opens "Brightwater SOC practice range" from My Events and
launches it. The page follows the launch's stages (Status: Creating, Planning, Applying),
then shows the active event (Open Event, End Event, the time left). A launch takes about
12 s (Planning at 2 s, Applying at 6 s); the waits between stages are cut (hidden spans).
Then the analyst clicks Open Event: Alloy sends the browser to Player's page for the event's
copy of the view ("Brightwater SOC practice range - SOC Analyst 1", about 2 s, signed in
through the same Keycloak session; the load is cut), which opens on its first tab, Gallery,
with Team: SOC and the tabs Gallery, CITE and SOC Runbook. The copy has no VM tab, and the
scene opens no other tab.

Launching creates an event, so setup() ends and deletes every event an earlier take left
and what it left in Player, Caster and Steamfitter (seed helper); the template page then
shows Launch. The event stays active for the next scenes (event, end)."""

from demo_videos import seeding
from demo_videos.recorder import css_init_js

TEMPLATE = "Brightwater SOC practice range"
#: The event's copy of the Player view: Alloy names it "<template> - <user's name>".
EVENT_VIEW = TEMPLATE + " - SOC Analyst 1"
DESCRIPTION = "Your own copy of the Brightwater exercise for the SOC team."

#: Camera CSS for the Player page that Open Event opens: the same Gallery workaround as
#: videos/_shared/app-css/player.css, which the recorder adds only to Player takes (this is
#: an Alloy take). Kept here rather than in a shared alloy.css, so that no other video's
#: content hash changes.
#: Upstream: Gallery's card source label is nowrap with an ellipsis. In Player's Gallery tab
#: the cards are 300 px wide, so "Allegheny Regional Cyber Response Team" is cut to
#: "Allegheny Regional Cyber Response ...". Let it wrap.
PLAYER_CAMERA_CSS = ("app-archive .card-meta .source-name { white-space: normal !important; "
                     "overflow: visible !important; text-overflow: clip !important; }")


def status(page):
    """The launch card's "Status: <stage>" line (the same element through every stage)."""
    return page.locator("h3").filter(has_text="Status:")


def setup(demo, vars):
    alloy = seeding.module("alloy")
    alloy.delete_events(seeding.app(vars["stack"], "alloy", log=lambda m: None))
    page = demo.page
    page.reload(wait_until="load")
    page.get_by_text(TEMPLATE, exact=True).wait_for(timeout=30000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def run(demo, vars):
    page = demo.page
    live = not demo.dry_run  # a dry run doesn't launch

    demo.beat("list")
    demo.hover(page.get_by_text("My Events", exact=True), dwell_s=1.0)
    demo.hover(page.get_by_text(TEMPLATE, exact=True), dwell_s=1.2)
    demo.hover(page.get_by_text(DESCRIPTION, exact=True), dwell_s=1.5)

    demo.beat("open")
    demo.click(page.get_by_text(TEMPLATE, exact=True))
    launch = page.get_by_role("button", name="Launch", exact=True)
    with demo.hidden():
        demo.wait(launch, timeout_s=20)
        page.wait_for_load_state("networkidle")
    demo.hover(page.get_by_text(DESCRIPTION, exact=True), dwell_s=1.0)
    demo.hover(page.get_by_text("Duration: 4 hours", exact=True), dwell_s=1.0)

    demo.beat("launch")
    demo.hover(launch, dwell_s=1.5)
    demo.click(launch, submits=True)
    if live:
        demo.wait(page.get_by_text("Status: Creating", exact=True), timeout_s=3)
        demo.hover(status(page), dwell_s=1.2)

    demo.beat("planning")
    if live:
        with demo.hidden():
            demo.wait(page.get_by_text("Status: Planning", exact=True), timeout_s=120)
        demo.hover(page.get_by_text("Please wait!", exact=True), dwell_s=1.2)
        demo.hover(status(page), dwell_s=1.5)

    demo.beat("applying")
    if live:
        with demo.hidden():
            demo.wait(page.get_by_text("Status: Applying", exact=True), timeout_s=120)
        demo.hover(page.get_by_text("Please wait!", exact=True), dwell_s=1.5)
        demo.hover(status(page), dwell_s=2.0)

    demo.beat("active")
    if live:
        open_event = page.get_by_role("button", name="Open Event")
        with demo.hidden():
            demo.wait(open_event, timeout_s=120)
            page.wait_for_timeout(800)
        demo.hover(page.locator("label.duration-label, label.duration-label-warn").first, dwell_s=1.5)
        demo.hover(page.get_by_role("button", name="End Event"), dwell_s=0.8)
        demo.hover(open_event, dwell_s=1.0)

    demo.beat("player")
    if live:
        page.context.add_init_script(css_init_js(PLAYER_CAMERA_CSS))  # every frame of the next page
        demo.click(open_event)
        title = page.get_by_text(EVENT_VIEW, exact=True).first
        with demo.hidden():  # Alloy hands over to Player (same sign-in), which loads the view
            demo.wait(page.get_by_text("SOC Runbook", exact=True).first, timeout_s=60)
            demo.wait(title, timeout_s=30)
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(1500)  # the Gallery tab fills in
        # Not the view's title (Player shows the full name in a tooltip on hover) and not
        # "Team:" (its tooltip shows the team's id): the pointer walks the app tabs only.
        demo.hover(page.get_by_text("Gallery", exact=True).first, dwell_s=1.5)
        with demo.keep():  # walk the tabs; none is opened
            demo.hover(page.get_by_text("CITE", exact=True).first, dwell_s=1.2)
            demo.hover(page.get_by_text("SOC Runbook", exact=True).first, dwell_s=1.2)
            demo.hover(page.get_by_text("Gallery", exact=True).first, dwell_s=1.6)
