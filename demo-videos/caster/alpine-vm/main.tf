# One Alpine VM, a linked clone of an Alpine template, on Proxmox (README.md).
# Credentials come from the environment, never from these files: PROXMOX_VE_ENDPOINT and
# PROXMOX_VE_API_TOKEN (in Caster, from the Environment Set "Proxmox"; README.md here).
terraform {
  required_version = ">= 1.5"
  required_providers {
    proxmox = {
      source  = "bpg/proxmox"
      version = "0.125.0"
    }
  }
}

provider "proxmox" {
  # endpoint and api_token from PROXMOX_VE_ENDPOINT / PROXMOX_VE_API_TOKEN. TLS is verified
  # (the Proxmox CA is on SSL_CERT_DIR / SSL_CERT_FILE); no SSH: everything here is API-only.
  insecure = false
}

resource "proxmox_virtual_environment_vm" "alpine" {
  node_name   = var.node
  vm_id       = var.vm_id
  name        = var.vm_name
  pool_id     = var.pool
  description = "Alpine VM from Terraform (caster/alpine-vm), linked clone of VMID ${var.template_vmid}."
  tags        = ["caster", "alpine"]

  clone {
    vm_id = var.template_vmid
    full  = false
  }

  # As the template: 1 vCPU, 512 MiB.
  cpu {
    cores = 1
    type  = "kvm64"
  }

  memory {
    dedicated = 512
  }

  network_device {
    bridge = var.bridge
    model  = "virtio"
  }

  agent {
    enabled = true
    timeout = "3m"
  }

  # The template's cloud-init drive is ide0.
  initialization {
    interface    = "ide0"
    datastore_id = var.datastore

    user_account {
      username = var.username
      keys     = [trimspace(var.ssh_public_key)]
    }

    ip_config {
      ipv4 {
        address = "dhcp"
      }
    }
  }

  operating_system {
    type = "l26"
  }

  started         = true
  on_boot         = false
  stop_on_destroy = true
}

locals {
  # The guest agent's addresses, one list per interface; the first non-loopback IPv4 one.
  ipv4 = [for a in flatten(proxmox_virtual_environment_vm.alpine.ipv4_addresses) : a if a != "127.0.0.1"]
}

output "vm_id" {
  value = proxmox_virtual_environment_vm.alpine.vm_id
}

output "ipv4_address" {
  description = "The VM's IPv4 address, from the guest agent."
  value       = length(local.ipv4) > 0 ? local.ipv4[0] : null
}
