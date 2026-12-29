# Steamfitter: Scenario Automation

Target length: about 2-3 minutes

## Title Card

- **Steamfitter**: scenario automation.

## Intro Slides (1-3)

- Steamfitter schedules and runs actions against exercise VMs.
- Concepts: **scenario template**, **scenario**, **task**, **trigger**.

## Demo Scenes

1. **Build the task tree** (`planner`): the planner builds the scenario template
   "Brightwater injects" as a task tree. Tasks include "drop ransom note on `HSM-HMI-02`" and
   "stop the historian service on `HIST-01`". They have time-based triggers, plus follow-on tasks
   that run on success or failure.
2. **VM selection** (`planner`): tasks target VMs by name pattern; show how the VM selection
   works.
3. **Run a scenario** (`planner` or `facilitator`): start a scenario from the template and
   watch the task results.

## Outro

- The Crucible outro, with one line of narration pointing to the
  [Crucible documentation](https://cmu-sei.github.io/crucible/).
- The video covers: scenario templates, the task tree, triggers, VM selection, running a scenario.

## Notes for Scripting

- If your stack has no StackStorm or no VMs for the tasks, the tasks fail. Show the task tree
  and the scenario, keep failed task results off camera, and don't narrate what the stack lacks (Revision 3, rule 1).
