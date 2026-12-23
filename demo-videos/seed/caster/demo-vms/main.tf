# Two real VMs on the range's Proxmox, cloned from the project's templates, and in Player
terraform {
  required_providers {
    proxmox  = { source = "bpg/proxmox", version = "0.125.0" }
    crucible = { source = "cmu-sei/crucible", version = "2.8.0" }
  }
}

# Credentials come from the project's Environment Sets "Proxmox" and "Player"
provider "proxmox" {}
provider "crucible" {}

locals {
  vms = {
    desktop = { template = var.desktop_template, cores = 2, memory = 2048 }
    server  = { template = var.server_template, cores = 1, memory = 512 }
  }
}

resource "proxmox_virtual_environment_vm" "vm" {
  for_each  = local.vms
  name      = "${var.name_prefix}${each.key}"
  vm_id     = var.vm_ids[each.key]
  node_name = var.node
  pool_id   = var.pool

  clone {
    vm_id   = each.value.template
    full    = false
    retries = 3 # two clones at once can wait on the storage lock
  }

  cpu {
    cores = each.value.cores
    type  = "x86-64-v2-AES"
  }

  memory { dedicated = each.value.memory }

  network_device { bridge = var.bridge }

  # the guest agent reports addresses; the run doesn't wait for them
  agent {
    enabled = true
    wait_for_ip { disabled = true }
  }

  # cloud-init: a login user and an address from DHCP
  initialization {
    interface    = "ide0"
    datastore_id = var.datastore
    upgrade      = false

    user_account {
      username = "brightwater"
      keys     = [var.ssh_public_key]
    }

    ip_config {
      ipv4 {
        address = "dhcp"
      }
    }
  }

  started         = true
  stop_on_destroy = true
}

# Each VM on the Player team's VM list, with its console in the browser
resource "crucible_player_virtual_machine" "vm" {
  for_each = proxmox_virtual_environment_vm.vm
  name     = each.value.name
  team_ids = [var.player_team_id]

  proxmox_vm_info {
    id   = each.value.vm_id
    node = each.value.node_name
  }
}
