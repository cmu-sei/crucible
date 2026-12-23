"""cite / compare: at move 2, soc-1 reads the new situation, goes back to move 1 on the
scoresheet, and switches between the team's score (40), the group average (32) and the
official score (48).

Read-only, but it needs what `scoring` and `facilitator` leave: setup() submits SOC's
move 1 and puts the evaluation at move 2."""

from demo_videos import seeding


def setup(demo, vars):
    cite = seeding.module("cite")
    s = seeding.app(vars["stack"], "cite", log=lambda m: None)
    cite.set_move(s)
    cite.set_team_score(s, scored=True)
    cite.set_move(s, 2)
    page = demo.page
    nxt = page.locator('button[title="Next Move"], button[data-wt-title="Next Move"]')
    prev = page.locator('button[title="Previous Move"], button[data-wt-title="Previous Move"]')
    # CITE works out whether Previous Move is enabled only when the shown move changes, and
    # on a page load that happens before the move list reaches the toolbar: after a load the
    # arrow stays disabled on move 2 (evaluation-info isMinMoveNumber). Stepping from move 1
    # to move 2 in the app works it out again. So open the scoresheet on move 1 (CITE keeps
    # the shown move per evaluation in localStorage `uiState`), step forward, and go to the
    # dashboard in the app, not by loading the page, which would make the arrow stale again.
    page.evaluate("""id => {
      const s = JSON.parse(localStorage.getItem('uiState') || '{}');
      s.evaluationMoveNumber = Object.assign(s.evaluationMoveNumber || {}, {[id]: 1});
      localStorage.setItem('uiState', JSON.stringify(s));
    }""", cite.EVALUATION_ID)
    page.goto(page.url.split("?")[0] + f"?evaluation={cite.EVALUATION_ID}&section=scoresheet", wait_until="load")
    demo.wait(page.get_by_text("Functional impact", exact=True), timeout_s=30)
    demo.wait(page.get_by_text("Move 1 of 2", exact=False), timeout_s=30)
    nxt.click()
    demo.wait(page.get_by_text("Move 2 of 2", exact=False), timeout_s=30)
    demo.wait(lambda: prev.count() == 1 and prev.is_enabled(), timeout_s=30)
    page.locator('button[title="Dashboard"], button[data-wt-title="Dashboard"]').click()
    demo.wait(page.get_by_text("Containment", exact=True), timeout_s=30)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1000)


def chip(page, label):
    return page.locator("li.score-chip").filter(has=page.locator(".score-type", has_text=label))


def run(demo, vars):
    page = demo.page
    card = page.locator("mat-card.situation-card")

    demo.beat("move2")
    demo.hover(page.get_by_text("Move 2 of 2", exact=False), dwell_s=0.5)
    demo.hover(card.get_by_text("Containment", exact=True), dwell_s=0.5)
    demo.hover(card.get_by_text("reached the OT network", exact=False), dwell_s=0.8)
    demo.hover(page.get_by_text("Previous Moves", exact=True), dwell_s=0.4)
    demo.hover(card.get_by_text("Containment", exact=True), dwell_s=0.4)

    demo.beat("back")
    demo.click(page.locator('button[data-wt-title="Scoresheet"]'))
    demo.wait(page.get_by_text("Functional impact", exact=True))
    # the move toolbar re-renders once the scoresheet has loaded: let it settle before the click
    # and Previous Move stays disabled (pointer-events: none, so a click lands on the toolbar
    # behind it) until CITE has loaded the earlier move: on a busy renderer that took over 3 s
    # (after a page load it never does: see setup())
    prev = page.locator('button[data-wt-title="Previous Move"]')

    def previous_move_enabled():
        return prev.count() == 1 and prev.is_enabled()

    with demo.hidden():
        page.wait_for_load_state("networkidle")
        demo.wait(previous_move_enabled, timeout_s=30)
    demo.hover(page.get_by_text("Move 2 of 2", exact=False), dwell_s=0.4)
    demo.click(prev)
    demo.wait(page.get_by_text("Answered 4 of 4", exact=True))
    demo.hover(page.locator(".score-value").first, dwell_s=0.6)

    demo.beat("group")
    demo.click(page.get_by_role("button", name="Group Avg"))
    demo.hover(page.locator(".score-value").first, dwell_s=0.6)
    demo.hover(chip(page, "Team"), dwell_s=0.6)

    demo.beat("official")
    demo.click(page.get_by_role("button", name="Official"))
    demo.hover(page.locator(".score-value").first, dwell_s=0.6)
    demo.hover(page.locator(".option-row", has_text="A plant system is degraded"), dwell_s=0.6)

    demo.beat("gap")
    with demo.keep():
        demo.hover(chip(page, "Team"), dwell_s=0.6)
        demo.hover(chip(page, "Group Avg"), dwell_s=0.6)
        demo.hover(chip(page, "Official"), dwell_s=0.8)
        demo.hover(page.locator("h2.level-name", has_text="Level 1 - Medium"), dwell_s=1.0)
        demo.hover(chip(page, "Official"), dwell_s=0.5)
        demo.hover(chip(page, "Team"), dwell_s=0.5)
        # park beside the summary, off the chips the viewer is reading
        demo.hover(page.get_by_text("30-54.99", exact=True), dwell_s=0.6)
