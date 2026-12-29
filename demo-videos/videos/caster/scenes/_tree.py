"""Locators for Caster's project tree (the left-hand panel), shared by the caster scenes.

The tree is nested Material expansion panels: a directory's header, then the sections
FILES, WORKSPACES, DIRECTORIES and DESIGNS inside it. A workspace is a panel too: its name
opens the workspace, its header's chevron folds out the workspace's own files. Section
names repeat at every level: with exercise-network and team-network both open, the first visible
"FILES" is exercise-network's and the last is team-network's.
"""

import re

PROJECT_ID = "59a0fe40-17e9-5814-bbc7-00526d776817"  # ids.CASTER_NETWORK_PROJECT
ROOT = "exercise-network"
TEAM = "team-network"


def _exact(text):
    return re.compile(rf"^\s*{re.escape(text)}\s*$")


def directory(page, name):
    """A directory's header (exercise-network, team-network)."""
    return page.locator("mat-expansion-panel-header:visible").filter(
        has=page.locator("strong").filter(has_text=_exact(name)))


def section(page, name, which="last"):
    """A section header (FILES, WORKSPACES, DIRECTORIES): the first or the last visible."""
    loc = page.locator("mat-expansion-panel-header:visible").filter(
        has=page.locator("strong").filter(has_text=_exact(name)))
    return loc.first if which == "first" else loc.last


def link(page, name):
    """A file or workspace name in the tree."""
    return page.locator("a.link-text:visible").filter(has_text=_exact(name))


def workspace_header(page, name):
    """A workspace's header in the tree: clicking it (off the name) folds its files out."""
    return page.locator("mat-expansion-panel-header:visible").filter(has=link(page, name))


def chevron(header):
    return header.locator(".mat-expansion-indicator")


def open_tree(page, *, team_files=False, workspaces=False):
    """Off camera: unfold exercise-network > DIRECTORIES > team-network, then optionally
    team-network's FILES and WORKSPACES."""
    directory(page, ROOT).click()
    section(page, "DIRECTORIES", "first").click()
    directory(page, TEAM).wait_for()
    directory(page, TEAM).click()
    page.wait_for_timeout(500)
    if team_files:
        section(page, "FILES").click()
        link(page, "workstations.tf").wait_for()
    if workspaces:
        section(page, "WORKSPACES").click()
        link(page, "soc").wait_for()
    page.wait_for_timeout(500)


def settle(page):
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)  # a busy page at capture start makes ffmpeg duplicate a frame


def editor_line(page, text):
    """A line of the Monaco editor that contains `text`."""
    return page.locator(".monaco-editor .view-line:visible").filter(has_text=text)
