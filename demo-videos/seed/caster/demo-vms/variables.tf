# The range's Proxmox: node, pool, storage and network
variable "node" {
  type    = string
  default = "pve"
}

variable "pool" {
  type    = string
  default = "crucible"
}

variable "datastore" {
  type    = string
  default = "local-lvm"
}

variable "bridge" {
  type    = string
  default = "vmbr0"
}

# Your Proxmox templates, with cloud-init and qemu-guest-agent (seed/README.md)
variable "desktop_template" {
  description = "VMID of an Ubuntu Desktop template"
  type        = number
  default     = 12901
}

variable "server_template" {
  description = "VMID of an Alpine server template"
  type        = number
  default     = 12900
}

# The default is a placeholder: a real ed25519 key whose private half was discarded
variable "ssh_public_key" {
  description = "Public key for the brightwater user"
  type        = string
  default     = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIJz2S82yttDN8avDbp1WR6CIzw/m7iDbHjYUO8qm6GvH placeholder"
}

# The VMs' names and ids (seed/player_vms.py sets other ones for the Player video's VMs)
variable "name_prefix" {
  type    = string
  default = "bw-demo-"
}

variable "vm_ids" {
  type = map(number)
  default = {
    desktop = 12101
    server  = 12102
  }
}

# Player: the team whose VM list gets the VMs
variable "player_team_id" {
  description = "Brightwater Ransomware Exercise > Plant OT"
  type        = string
  default     = "282be03a-08a4-5c2b-9411-49182860581f"
}
