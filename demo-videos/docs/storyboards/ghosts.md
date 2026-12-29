# GHOSTS: Realistic User Activity (NPCs)

Target length: about 2-3 minutes

## Title Card

- **GHOSTS**: realistic user activity (NPCs).

## Intro Slides (1-3)

- GHOSTS simulates the people on a network, so the environment has normal activity for
  responders to sort through.
- Concepts: **client/machine**, **group**, **timeline**, **NPC**.

## Demo Scenes

1. **Machines and groups** (`admin`): the GHOSTS UI lists the machines (seeded, or a GHOSTS
   client) in groups: mill office staff, engineers, and control room operators.
2. **Timeline** (`admin`): a timeline for the engineers group: browsing, email, documents,
   and remote shell sessions, on a work-hours schedule.
3. **NPCs and timeline push** (`admin`): NPC personas for the mill's staff, and pushing a
   changed timeline to a group.
4. **Activity reports** (`admin`): what each machine did, which becomes the background noise
   the Security Operations Center (SOC) has to separate from the attacker.

## Outro

- The Crucible outro, with one line of narration pointing to the
  [Crucible documentation](https://cmu-sei.github.io/crucible/).
- The video covers: machines and groups, timelines, NPC personas, pushing timelines, activity reports.

## Notes for Scripting

- The seed posts the machines' activity the way a GHOSTS client reports it, so no client has
  to run (`seed/README.md`, GHOSTS). Narrate what GHOSTS does, not how the recording stack
  runs (Revision 3, rule 1).
- Keep pages that need Grafana or n8n off camera unless your stack runs them.
