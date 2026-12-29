"""cite / model: the administrator expands the Brightwater evaluation (its moves and teams),
then finds its scoring model under Show All, opens its categories and previews it.

Shows the evaluation's current move, so setup() puts it back at move 1 (a take of
`facilitator` advances it). Nothing is saved."""

from demo_videos import seeding

EVALUATION = "Brightwater Ransomware Exercise"
MODEL = "Brightwater incident impact"


def panel(page, title):
    """A mat-expansion-panel and its header, by the header's text."""
    header = page.locator("mat-expansion-panel-header", has_text=title)
    return page.locator("mat-expansion-panel", has=header), header


def setup(demo, vars):
    cite = seeding.module("cite")
    cite.set_move(seeding.app(vars["stack"], "cite", log=lambda m: None))
    page = demo.page
    page.reload(wait_until="load")
    demo.wait(page.get_by_role("cell", name=EVALUATION, exact=True), timeout_s=30)
    # the admin pages keep loading for a moment (docs/video-authoring.md, pitfalls)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def run(demo, vars):
    page = demo.page

    demo.beat("open")
    row = page.get_by_role("row").filter(has_text=EVALUATION).first
    demo.hover(page.get_by_text("Evaluations", exact=True).first, dwell_s=0.4)
    demo.hover(page.get_by_role("cell", name=EVALUATION, exact=True), dwell_s=0.8)
    demo.click(page.get_by_role("cell", name=EVALUATION, exact=True))
    moves, moves_header = panel(page, "Moves")
    demo.wait(moves_header)
    demo.hover(row.get_by_text("Exercise Admin", exact=True), dwell_s=0.6)

    demo.beat("moves")
    demo.click(moves_header)
    demo.wait(moves.get_by_text("Recovery", exact=True))
    demo.hover(moves.get_by_text("Detection", exact=True), dwell_s=0.4)
    demo.hover(moves.get_by_text("Containment", exact=True), dwell_s=0.4)
    demo.hover(moves.get_by_text("Recovery", exact=True), dwell_s=0.4)
    demo.hover(row.locator(".move-number"), dwell_s=0.8)
    demo.click(moves_header)  # fold it again

    demo.beat("teams")
    teams, teams_header = panel(page, "Teams")
    demo.click(teams_header)
    demo.wait(teams.get_by_text("Exercise Control", exact=True))
    demo.hover(teams.get_by_text("SOC", exact=True).last, dwell_s=0.4)
    demo.hover(teams.get_by_text("Plant OT", exact=True), dwell_s=0.4)
    demo.hover(teams.get_by_text("Incident Command", exact=True), dwell_s=0.4)
    demo.hover(teams.get_by_text("Exercise Control", exact=True), dwell_s=0.6)
    demo.hover(teams.get_by_text("Exercise control", exact=True), dwell_s=0.6)
    # the narration runs on about the facilitators: keep the pointer moving over their row
    demo.hover(teams.get_by_text("EXCON", exact=True), dwell_s=0.4)
    demo.hover(teams.get_by_text("Response team", exact=True).first, dwell_s=0.4)
    demo.hover(teams.get_by_text("Response team", exact=True).last, dwell_s=0.4)
    demo.hover(teams.get_by_text("Exercise Control", exact=True), dwell_s=0.4)
    demo.hover(teams.get_by_text("Exercise control", exact=True), dwell_s=0.4)

    demo.beat("model")
    demo.click(page.get_by_text("Scoring Models", exact=True).first)
    show_all = page.get_by_text("Show All", exact=True)
    demo.wait(show_all)
    with demo.hidden():  # the list loads
        page.wait_for_load_state("networkidle")
    demo.click(show_all)
    demo.wait(page.get_by_role("cell", name=MODEL, exact=True))
    demo.hover(page.get_by_role("cell", name=MODEL, exact=True), dwell_s=0.6)
    demo.hover(page.get_by_role("row").filter(has_text=MODEL).get_by_text("Exercise Admin", exact=True), dwell_s=0.5)
    demo.hover(page.get_by_text("Show All", exact=True), dwell_s=0.6)

    demo.beat("categories")
    demo.click(page.get_by_role("cell", name=MODEL, exact=True))
    cats, cats_header = panel(page, "Scoring Categories")
    demo.click(cats_header)
    demo.wait(cats.get_by_text("Recoverability", exact=True))
    for name in ("Functional impact", "Information impact", "Safety impact", "Recoverability"):
        demo.hover(cats.get_by_text(name, exact=True), dwell_s=0.4)

    demo.beat("preview")
    demo.click(page.locator(f'button[data-wt-title="Preview {MODEL}"]'))
    demo.wait(page.get_by_text("For All Moves", exact=True))
    with demo.keep():
        demo.hover(page.get_by_text("Some business services slowed", exact=True), dwell_s=0.5)
        demo.hover(page.get_by_text("25", exact=True).first, dwell_s=0.8)
        # the wheel doesn't scroll this pane: stay on what's in view
        demo.hover(page.get_by_text("Engineering files encrypted", exact=True), dwell_s=0.6)
        demo.hover(page.get_by_text("Control or safety data lost", exact=True), dwell_s=0.6)
        demo.hover(page.get_by_text("For All Moves", exact=True), dwell_s=1.0)
