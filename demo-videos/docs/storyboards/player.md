# Player: The Exercise Portal

Target length: about 2-3 minutes

## Title Card

- **Player**: the exercise portal.

## Intro Slides (1-3)

- Player is where participants and facilitators enter an exercise.
- Concepts: **view**, **team**, **application**.

## Demo Scenes

1. **Create the view** (`admin`): admin creates the view "Brightwater Ransomware Exercise"
   with the teams Security Operations Center (SOC), Plant OT, and Incident Command.
2. **Add applications** (`admin`): admin adds applications to the view (Gallery, CITE, a VM
   list, an external runbook URL) and chooses which teams see which application.
3. **Users and permissions** (`admin`): admin assigns users to teams and roles, and shows view
   permissions.
4. **Participant view** (`soc-1`): `soc-1` signs in and sees their team view and the
   application tabs, and switches between them.
5. **Facilitator view** (`facilitator`): the facilitator switches between team views to see
   what each team sees.

## Outro

- The Crucible outro, with one line of narration pointing to the
  [Crucible documentation](https://cmu-sei.github.io/crucible/).
- The video covers: views, teams, applications, user assignment, the participant and facilitator views.

## Notes for Scripting

- The "Virtual Machines" tab shows two real VMs on Proxmox, which the seed deploys through
  Caster (`seed/README.md`, Player VMs). Without a Proxmox server, leave the VM scene out.
