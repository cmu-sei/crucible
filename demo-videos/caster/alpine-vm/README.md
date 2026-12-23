# Caster Alpine VM Example

This directory is a Caster-ready Terraform configuration (`bpg/proxmox` 0.125.0). It makes a **linked clone** of an Alpine template on Proxmox, with a cloud-init user that has your Secure Shell (SSH) key, DHCP, and the guest agent on. The output `ipv4_address` is the address the guest agent reports.

It's optional. The `caster_proxmox` seed (`seed/caster_proxmox.py`) puts these files in the Caster project "Proxmox demo", but only when Caster has an Environment Set named `Proxmox`. Without one, the seed skips the project and still succeeds. See the "Proxmox" section of `seed/README.md` for what to set up in Caster.

## Credentials

These files hold no credentials. The provider reads `PROXMOX_VE_ENDPOINT`, `PROXMOX_VE_API_TOKEN` (`<token_id>=<token_secret>`), and `PROXMOX_VE_INSECURE`. In Caster they come from the Environment Set `Proxmox`, which Caster passes only to the runs of the projects the set is assigned to. The seed assigns it to "Proxmox demo" and to the Caster video's "Brightwater Exercise Network", and takes it off every other project and project group, so no other project's editors can read the token through their Terraform.

## Variables

| Name | Default | Notes |
| --- | --- | --- |
| `vm_id` | (required) | A free Virtual Machine Identifier (VMID) in 12000-12899; keep 12900-12999 for templates |
| `ssh_public_key` | (required) | One OpenSSH public key line |
| `vm_name` | `alpine-vm` | A hostname label: letters, digits, and hyphens |
| `username` | `alpine` | The cloud-init user, in `wheel`, with `doas` and no password |
| `node` | `pve` | The Proxmox node that holds the template |
| `template_vmid` | `12900` | Your Alpine template's VMID |
| `pool` | `crucible` | The resource pool for the VM; it must exist |
| `datastore` | `local-lvm` | The datastore for the cloud-init drive |
| `bridge` | `vmbr0` | The network bridge for the network interface |

Set the ones that differ on your Proxmox in a `.tfvars` file of the workspace. The seed creates the "Proxmox demo" workspace's `terraform.auto.tfvars` once (VMID 12800, `vm_name = "caster-demo"`, and a placeholder SSH key nobody holds the private key of) and never overwrites it, so put your own key and settings there.

A linked clone needs its template: destroy the VMs before you rebuild the template.

## The Template

The template is an Alpine Linux VM with `cloud-init` and `qemu-guest-agent` installed, an empty Cloud-Init drive, no passwords, and no keys. Build it however you like, then convert it to a template. The seed never deletes it: it only ever deletes VMs in its own VMID blocks whose names have its prefixes, and never a template.

## The Project in Caster

The seeded project is **"Proxmox demo"** (`ids.seed_id("caster", "project", "proxmox-demo")`), with the directory `alpine-vm` and the workspace `demo`. The seed puts `main.tf` and `variables.tf` back from this directory on every run.

`demo-videos seed --app caster_proxmox --reset` deletes the project, unless a workspace still has resources in its state. Destroy those first.
