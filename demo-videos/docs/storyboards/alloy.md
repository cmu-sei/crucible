# Alloy: On-Demand Events

Target length: about 2-3 minutes

## Title Card

- **Alloy**: on-demand events.

## Intro Slides (1-3)

- Alloy ties the other apps together into a launchable event.
- Concepts: **event template**, **event**.

## Demo Scenes

1. **Build an event template** (`planner`): the planner builds an event template that links a
   Player view, a Caster directory and a Steamfitter scenario template.
2. **Launch an event** (participant, e.g. `soc-1`): the user launches an event from the
   template and watches its status move through its stages.
3. **Use and end the event** (same user): the event's Player view opens with the user's team;
   the user ends the event and it tears down.

## Outro

- The Crucible outro, with one line of narration pointing to the
  [Crucible documentation](https://cmu-sei.github.io/crucible/).
- The video covers: event templates, launching an event, its stages, ending it.

## Notes for Scripting

- The seeded Caster directory uses only the `null`, `random`, and `local` providers, so a
  launch creates no VMs and finishes in seconds (`seed/README.md`, Alloy).
