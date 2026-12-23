"""Locators shared by the GHOSTS scenes (not a scene: no setup/run)."""


def row(page, text):
    """A table row (Angular Material) whose cells contain `text` exactly."""
    return page.locator("tr.mat-mdc-row").filter(has=page.get_by_role("cell", name=text, exact=True))


def menu_item(page, label):
    return page.get_by_role("menuitem", name=label, exact=True)


def dialog(page):
    return page.locator("mat-dialog-container")


def settle(page, ms=1200):
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(ms)
