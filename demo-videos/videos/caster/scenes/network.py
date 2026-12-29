"""caster / network: team-network's files: the team's networks and router, the
workstations (cloned from a template, with CPU, memory, disk and NIC), cloud-init, and the
Player registration (read-only, nothing is saved).

setup() puts the seeded files back and unfolds the tree to team-network (folded)."""

import importlib.util
from pathlib import Path

from demo_videos import seeding

_spec = importlib.util.spec_from_file_location("caster_tree", Path(__file__).with_name("_tree.py"))
tree = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tree)


def setup(demo, vars):
    caster = seeding.module("caster")
    caster.seed(seeding.app(vars["stack"], "caster", log=lambda m: None))
    page = demo.page
    page.reload(wait_until="load")
    tree.open_tree(page)
    tree.settle(page)


def run(demo, vars):
    page = demo.page
    line = lambda text: tree.editor_line(page, text)  # noqa: E731

    def open_file(name, first_line):
        demo.click(tree.link(page, name))
        with demo.hidden():  # the editor loads the file
            demo.wait(line(first_line))

    demo.beat("tree")
    demo.click(tree.section(page, "FILES"))
    demo.wait(tree.link(page, "workstations.tf"))
    for name in ("network.tf", "router.tf", "workstations.tf", "cloud-init.tf", "servers.tf"):
        demo.hover(tree.link(page, name), dwell_s=0.3)

    demo.beat("segments")
    open_file("network.tf", "segments = {")
    demo.hover(line("users   = 10"), dwell_s=0.6)
    demo.hover(line("servers = 20"), dwell_s=0.6)
    demo.hover(line('resource "proxmox_sdn_vnet" "segment"'), dwell_s=0.5)
    demo.hover(line('alias = "${var.team_name}'), dwell_s=0.7)
    open_file("router.tf", 'resource "proxmox_virtual_environment_vm" "router"')
    demo.hover(line('bridge = "vmbr0"'), dwell_s=0.6)
    demo.hover(line('dynamic "network_device"'), dwell_s=0.6)

    demo.beat("workstations")
    open_file("workstations.tf", 'resource "proxmox_virtual_environment_vm" "workstation"')
    demo.hover(line("vm_id = local.templates.desktop"), dwell_s=0.6)
    demo.hover(line("cores = 2"), dwell_s=0.5)
    demo.hover(line("dedicated = 4096"), dwell_s=0.5)
    demo.hover(line("size         = 40"), dwell_s=0.5)
    demo.hover(line('segment["users"]'), dwell_s=0.6)
    demo.hover(line("var.workstation_count"), dwell_s=0.6)
    demo.hover(line("dedicated = 4096"), dwell_s=0.5)
    demo.hover(line('segment["users"]'), dwell_s=0.6)

    demo.beat("cloudinit")
    demo.hover(line("initialization {"), dwell_s=0.4)
    demo.hover(line("address = "), dwell_s=0.6)
    open_file("cloud-init.tf", "#cloud-config")
    demo.hover(line("#cloud-config"), dwell_s=0.4)
    demo.hover(line("hostname: "), dwell_s=0.5)
    demo.hover(line("packages: "), dwell_s=0.5)
    demo.hover(line('files    = {'), dwell_s=0.5)

    demo.beat("player")
    open_file("player.tf", 'resource "crucible_player_virtual_machine" "vm"')
    demo.hover(line('resource "crucible_player_virtual_machine" "vm"'), dwell_s=0.6)
    demo.hover(line("team_ids   = [var.player_team_id]"), dwell_s=0.6)
    demo.hover(line("proxmox_vm_info {"), dwell_s=0.5)
    with demo.keep():
        demo.hover(line("embeddable = true"), dwell_s=1.0)
