variable "node" {
  description = "Proxmox node that holds the template."
  type        = string
  default     = "pve"
}

variable "template_vmid" {
  description = "VMID of your Alpine template (cloud-init and qemu-guest-agent installed)."
  type        = number
  default     = 12900
}

variable "vm_id" {
  description = "VMID of the new VM: free, and in 12000-12899 (12900-12999 are kept for templates)."
  type        = number

  validation {
    condition     = var.vm_id >= 12000 && var.vm_id <= 12899 && floor(var.vm_id) == var.vm_id
    error_message = "vm_id must be a whole number in 12000-12899."
  }
}

variable "vm_name" {
  description = "Name of the new VM (a DNS-style name: letters, digits, hyphens)."
  type        = string
  default     = "alpine-vm"

  validation {
    condition     = can(regex("^[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?$", var.vm_name))
    error_message = "vm_name must be a DNS label: letters, digits and hyphens, at most 63 characters."
  }
}

variable "username" {
  description = "User that cloud-init creates (in wheel; doas without a password, no password login)."
  type        = string
  default     = "alpine"
}

variable "ssh_public_key" {
  description = "SSH public key for that user (one line, e.g. \"ssh-ed25519 AAAA... you@host\")."
  type        = string

  validation {
    condition     = can(regex("^(ssh-|ecdsa-|sk-)", trimspace(var.ssh_public_key)))
    error_message = "ssh_public_key must be an OpenSSH public key line."
  }
}

variable "pool" {
  description = "Proxmox resource pool for the VM."
  type        = string
  default     = "crucible"
}

variable "datastore" {
  description = "Datastore for the cloud-init drive (the template's disk stays where it is: linked clone)."
  type        = string
  default     = "local-lvm"
}

variable "bridge" {
  description = "Network bridge for the NIC."
  type        = string
  default     = "vmbr0"
}
