# Caster: Infrastructure as Code for Exercise Environments

Target length: about 2-3 minutes

## Title Card

- **Caster**: infrastructure as code for exercise environments.

## Intro Slides (1-3)

- Caster manages exercise environments as Terraform.
- Concepts: **project**, **directory**, **workspace**, **run**.

## Demo Scenes

1. **Project and files** (`planner` or `admin`): the project "Brightwater" holds a directory
   tree of `.tf` files (the business network, the engineering workstations, the OT network with
   the Human Machine Interface (HMI) screens and historian), edited in the browser.
2. **Add a module**: a versioned module is added from the module list, and its variables are
   filled in through the form.
3. **Workspaces**: each team gets its own workspace, with workspace variables.
4. **Plan and apply**: plan, review the plan output, apply. This uses `null`/`random`
   resources, so it really runs.
5. **Resources and state**: the resources created, then tainting or destroying one.

## Outro

- The Crucible outro, with one line of narration pointing to the
  [Crucible documentation](https://cmu-sei.github.io/crucible/).
- The video covers: projects, directories, modules, workspaces, plan and apply, resource state.

## Notes for Scripting

- Terraform runs for real. The illustrative `.tf` files that describe the Brightwater
  networks are never planned. The "demo-vms" directory clones two real VMs on Proxmox and
  registers them in Player, so plan and apply need a Proxmox server with the templates the
  seed expects (`seed/README.md`, Caster). Without one, leave those scenes out.
