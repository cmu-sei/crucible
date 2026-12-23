# Platform: Crucible From Plan to Training (Version 2.1)

This is version 2.1 of the platform storyboard. It follows the Revision 3 rules in
[video-authoring.md](../video-authoring.md#revision-3-binding-wins-over-the-rest-of-this-guide)
and section 10 there ("Platform Video"). The video is `videos/platform/`: its `video.yaml` and
scene scripts are the source of truth where they differ from this storyboard.

## Who It's For

Mission partners asking what Crucible is and what it can do for them. Most have run or sat
through a cyber exercise; none of them has seen Crucible. By the end they should picture their
own exercise on it and ask two questions: "how soon can we get this?" and "what else can it do
for us?". They should never have to ask "what did I just watch, and why?". The per-app videos
and the documentation answer the "what else". This video doesn't try to.

## Story Line

**One exercise, from plan to training, on one platform.** Ransomware hits Brightwater Steel
Works, a fictional steel mill, and three teams respond. The video follows that one exercise from
start to finish, and each step hands its result to the next:

1. Blueprint holds the plan, and one push sets up the apps the teams will use.
2. Caster builds the network from code, a copy for each team the plan names.
3. Alloy packages plan, network and injects so a team can launch them on demand.
4. Teams work in Player, the portal the launch lands in.
5. While they work, GHOSTS fills the network with simulated staff.
6. Steamfitter and Gallery deliver the injects on cue.
7. CITE turns each team's judgment into scores.
8. The scores drive the after-action review: the Security Operations Center (SOC) scored move one lower than the
   facilitators, because it missed the damage in the plant.
9. That gap becomes a TopoMojo lab (trace how the ransomware reached a plant control screen) that
   runs in a Gameboard skills day.

**Clarity first.** The opening says in two sentences what Crucible is (one platform, open
source) and what the viewer is about to see. Every step opens with the problem it solves for an organization, then shows the
app solving it. Its first line ties back to the step before ("Next, the teams need a network").
Every term (SOC, Plant OT, MSEL, move, Terraform, NPC, skills day) is explained where it first
appears, and each app the push sets up gets its job the first time it is spoken. The close sums
up what the platform did, end to end, in one line, invites the viewer to picture their own
exercise, and says again that Crucible is open source, next to the documentation.

**Breadth, not depth.** Each app gets its role in a few words and one or two moments that show
what it makes possible. Nothing here repeats an app video's feature tour.

**Tone.** A demonstration of what the platform does, never a pitch. The narration is concrete
and confident. It says what happens on screen and why that matters to an exercise team, with no
superlatives or hype words. The persuading comes from the flow itself: each app's output is the
next app's input, and nobody re-enters anything by hand.

## Proposed Length: About 6:30

**About 6:25 by the budget formula, so about 6:35-6:55 rendered** (the limit is 10:00). Version 2
ran about 5:50; the review changes add about 35 s. Why this length:

- **One sitting.** This is a handout for people new to Crucible. Many will watch it before or
  in a meeting, so it should fit in a short break. Ten apps at 18-48 s each tell the whole
  story, and each still gets a moment that sticks.
- **Depth lives elsewhere.** The ten app videos run 3-4 minutes each. Version 1 (9:10) retold much of
  them: contributors, file versions, task triggers, scoring rubrics. Cutting that retelling, not
  the story, keeps the length down.
- **Where the extra 35 s went.** Clarity, not features: the terms a newcomer needs (move,
  Terraform, skills day, what SOC and OT stand for), a job for each app the first time it is
  spoken, the teams' actual answers in CITE, the facilitators' reason for their score, and one
  "your own exercise" line in the close. One beat (`s2-done`) was cut.
- **Leave them wanting more.** A six-and-a-half-minute overview that ends on "each app has its
  own video" sends viewers to the app videos with a question in mind. A ten-minute one answers
  too much.
- **Room to grow.** About 3:30 stays free below 10:00, so the apps this version leaves out can
  join later without squeezing anything (see "Free time").

Don't grow it further: both reviewers advise against heading toward eight minutes, and extra
curiosity belongs in the per-app videos the close points to.

## Steps

Every narrated beat has a stable ID, `s<step>-<beat>` (for example `s4-launch`), for review
notes; `videos/platform/video.yaml` maps each ID to its scene and the reused script's beat.

Times are estimates: narration at 2.9 words a second, 2.2 s of fades per scene, plus the slide
holds. `demo-videos validate` uses the same method for budgets.

| # | Step | Why it matters to an organization | Scenes | Words | Time |
| --- | --- | --- | --- | --- | --- |
| 1 | Opening | Exercises usually take many tools and a lot of hand-work; Crucible does it on one open source platform | 1 (slides) | 93 | 0:38 |
| 2 | Plan, in Blueprint | A plan that lives in one place reaches every tool without retyping | 2 | 102 | 0:40 |
| 3 | Build, in Caster | Networks built from code scale to any number of teams and rebuild the same way | 1 | 78 | 0:29 |
| 4 | Launch, in Alloy | Teams practice on their own schedule, without waiting for someone to build a range | 1 | 115 | 0:42 |
| 5 | Run, in Player | Participants find everything in one place, and control sees what each team sees | 1 | 47 | 0:18 |
| 6 | Background, in GHOSTS | Defenders train against realistic noise, not an empty network | 2 | 85 | 0:34 |
| 7 | Injects, in Steamfitter and Gallery | The scenario unfolds on cue, the same way every run | 2 | 107 | 0:41 |
| 8 | Assess, in CITE | Every team judges the incident on the same scale, so the results compare | 3 | 120 | 0:48 |
| 9 | After action, in CITE | The debrief starts from facts, not impressions | 1 | 67 | 0:25 |
| 10 | Train, in TopoMojo and Gameboard | The gaps an exercise finds become practice that people can repeat and measure | 3 | 104 | 0:43 |
| 11 | Close | One platform did all of this; the per-app videos and the docs show the rest, and it's open source | 1 (slides) | 62 | 0:29 |
| | **Total** | | **18** | **980** | **about 6:25** |

---

## 1. Opening (About 38 Seconds)

**Why it matters:** an exercise usually means many separate tools and a lot of copying between
them. Crucible runs the whole thing on one platform.
**Takeaway:** what Crucible is, that it is open source, and that the next few minutes follow one
exercise through it.

Slide scene `opening`. Three beats cross-fade: the platform entry slate (which doubles as the
title card and thumbnail), the exercise, and the apps by phase.

- `s1-entry` **Entry slate** (the Crucible logo and wordmark, tagline "One exercise, from plan to
  training"): "Crucible runs cyber exercises and training on one platform, instead of many
  separate tools. Its apps are open source, from Carnegie Mellon University's Software
  Engineering Institute."
- `s1-exercise` **The exercise** (slide: "Brightwater Steel Works: a ransomware attack", three teams, three
  moves): "This video follows one exercise from plan to training. Ransomware hits Brightwater
  Steel Works, a fictional steel mill, and three teams respond. The SOC, the security operations
  center, watches the network. Plant OT, the operational technology team, runs the control
  systems. Incident Command makes the calls."

  <!-- vale crucible.OxfordComma = NO -->
- `s1-phases` **The apps by phase** (slide: five columns, Plan, Build, Run, Assess, Train, with each app's
  logo): "Crucible's ten apps cover five phases: plan, build, run, assess and train. This
  exercise passes through all five, in that order."

  <!-- vale crucible.OxfordComma = YES -->

## 2. Plan, in Blueprint (About 40 Seconds)

**Why it matters:** a plan kept in spreadsheets gets retyped into every tool; one plan in one
place sets them all up.
**Takeaway:** the plan drives the exercise, and one push builds it in the apps the teams use.

The planner, in Blueprint.

**The plan.**

- `s2-list` "Every exercise starts with a plan, and that plan has to reach every tool the teams
  use. In Blueprint, the planners write it as the MSEL, the master scenario events list. Each
  inject, or scenario event, has a time, a sender and the teams it reaches. Every inject belongs
  to a move, one stage of the exercise."

**One push.**

- `s2-settings` "When the plan is ready, the planner chooses the apps that Blueprint sets up from it."
- `s2-push` "One push builds the exercise in all three: the team portal in Player, the news feed
  in Gallery and the scoresheet in CITE. Nobody types the plan in twice."

(`s2-done` is cut: the take ends after `s2-push`, before the pushed objects' names are on screen.)

## 3. Build, in Caster (About 29 Seconds)

**Why it matters:** building a network by hand for every team doesn't scale, and no two copies
come out the same.
**Takeaway:** the network is code; each team gets an identical copy, and one more team is a small
change.

The planner, in Caster.

- `s3-list` "The plan names three teams, and each needs a network to defend. Building those by
  hand doesn't scale. Caster builds them from Terraform, code that describes a network. Each team
  gets a workspace: its own copy of the same network."
- `s3-vars` "A few lines per team set its name, its addresses and how many workstations it gets."
- `s3-compare` "The Plant OT team's copy differs only in those lines. To add a team, you add one
  workspace and one small file."

## 4. Launch, in Alloy (About 42 Seconds)

**Why it matters:** teams want to practice when it suits them, without waiting for someone to set
up a range.
**Takeaway:** the whole package (portal, network and injects) launches on demand, and lands the
user in their team's portal.

A SOC analyst launches a practice run.

- `s4-list` "With the network in code, teams can practice on their own time, without waiting for
  someone to set up a range. Alloy packages the team portal, that network and the scripted
  injects as an event anyone on the team can launch."
- `s4-open` "A SOC analyst opens it for a practice run before exercise day."
- `s4-launch` "One click starts it. Alloy copies the portal for this analyst."
- `s4-planning` "Caster plans a fresh network for the event."
- `s4-applying` "Then Caster builds it, and Alloy starts the event's scripted injects."
- `s4-active` "The practice run goes live, and its clock starts counting down."
- `s4-player` "The analyst lands in Player, the exercise portal, on the SOC team, with the news feed
  and the scoresheet already there."

## 5. Run, in Player (About 18 Seconds)

**Why it matters:** participants lose time hunting across tools, and facilitators need to see
what each team sees.
**Takeaway:** every team works in one portal, and the facilitator can look through any team's
eyes.

The facilitator, in Player, on exercise day.

- `s5-view` "On exercise day, nobody hunts for their tools: every team works in this same portal."
- `s5-tabs` "Each team's view holds its own apps. Incident Command's has Gallery for its news and
  CITE for its scores."
- `s5-menu` "The facilitator can switch to any team and see exactly what it sees."

## 6. Background, in GHOSTS (About 34 Seconds)

**Why it matters:** on an empty network the attacker is the only thing moving; real networks are
busy, and defenders need to practice finding the attack in that noise.
**Takeaway:** simulated staff make the network look lived in.

GHOSTS, as the exercise staff see it. One simulated person, Priya, from her profile to her
machine's activity.

**The people.**

- `s6-npcs` "While the teams work, the network can't sit empty, or the attacker is the only thing
  moving. GHOSTS fills it with simulated people: NPCs, non-player characters with jobs and
  colleagues."
- `s6-profile` "Priya, an engineer at the mill, has a profile that shapes what she does at her desk
  all day."

**Their work.**

- `s6-machine` "Her machine browses the intranet, sends mail and runs commands, the way a person at
  that desk would."
- `s6-noise` "The attacker's own sessions hide in ordinary work like this, and the SOC has to pick
  them out."

## 7. Injects, in Steamfitter and Gallery (About 41 Seconds)

**Why it matters:** an exercise is only fair, and only repeatable, if the incident unfolds on cue
the same way every time.
**Takeaway:** the scenario arrives on schedule, as tasks on the network and as news for the teams.

The facilitator starts the Steamfitter scenario; a Plant OT engineer reads Gallery.

**On the network.**

- `s7-scenario` "On top of that background, the incident has to unfold on cue, the same way every
  time the exercise runs. Steamfitter runs the technical side: scripted tasks on the exercise
  network, each on a schedule."
- `s7-start` "The facilitator starts the scenario, and the clock starts for every task."
- `s7-scheduled` "Each task waits for its moment, including a ransom note for an operator's screen."

**In the news.**

- `s7-wall` "Gallery, the news feed in the portal, carries the rest of the story: intel, news,
  social media and plant reports, and each team sees its own."
- `s7-open` "A Plant OT engineer reads that a melt shop workstation stopped responding: the first sign of
  trouble in the plant."

## 8. Assess, in CITE (About 48 Seconds)

**Why it matters:** without a shared scale, every team answers "how bad is it?" differently, and
nobody can compare the answers.
**Takeaway:** teams score the incident the same way, and the facilitator moves the whole exercise
forward.

A SOC analyst scores move one; the facilitator compares the teams and advances CITE, then Gallery.

**Scoring.**

- `s8-sheet` "As the incident grows, each team has to judge how bad it is, on one shared scale. In
  CITE, every team scores the move on the same scoresheet."
- `s8-pick` "The SOC picks the answer that fits for each impact category."
- `s8-summary` "The total is forty, a medium incident, for now."
- `s8-submit` "The analyst submits for the team."

**Comparing and moving on.**

- `s8-report` "The facilitator sees every team's answers side by side."
- `s8-split` "Incident Command calls it exposed business data. The SOC and Plant OT call it
  encrypted files. That split is worth a conversation."
- `s8-advance` "Then the facilitator takes the exercise to move two."

**Move two.**

- `s8-gallery-advance` "In Gallery, the facilitator advances too, and new articles reach every team."
- `s8-observe` "Plant OT has new reports waiting: move two brings the attack into the plant."

## 9. After Action, in CITE (About 25 Seconds)

**Why it matters:** debriefs drift into opinions; numbers keep them on what happened.
**Takeaway:** the after-action review starts from each team's own scores, set against the
facilitators'.

The SOC analyst, back on move one's scores.

- `s9-back` "After the exercise, the debrief needs facts, not impressions. Each team looks back at
  how it scored move one."
- `s9-group` "The SOC said forty. The average across the teams was thirty-two."
- `s9-official` "The facilitators scored it forty-eight: they saw that a plant system had already taken damage."
- `s9-gap` "That gap gives the after-action review its first topic: the SOC saw slow business
  services and missed the damage in the plant."

## 10. Train, in TopoMojo and Gameboard (About 43 Seconds)

**Why it matters:** a lesson fades unless people practice the skill the exercise exposed, and
trainers need to see who has it.
**Takeaway:** the gap becomes hands-on, scored practice that any team can run again.

The planner's lab in TopoMojo; the SOC's team plays it in Gameboard; the scoreboard.

- `s10-questions` "A lesson only sticks if people practice it, so the planner turns the gap into a
  lab. TopoMojo hosts hands-on labs, and this one has analysts trace how the ransomware reached a
  plant control screen."
- `s10-board` "Gameboard runs the lab as a scored challenge in a skills day, a training event with
  its own scoreboard."
- `s10-deploy` "As with the network in Caster, each team gets its own copy of the lab."
- `s10-answer` "The team works through the evidence and answers the questions."
- `s10-graded` "TopoMojo grades the answers, and the team scores full points."
- `s10-scoreboard` "The scoreboard ranks every team, so trainers see who's ready and who needs
  another round."

## 11. Close (About 29 Seconds)

**Why it matters:** the viewer leaves knowing what one platform did end to end, and where to go
next for their own organization.
**Takeaway:** the summary in one line, that their own exercise could take the same path, then the
per-app videos for "what else" and, since Crucible is open source, the documentation for "how
soon".

Slide scene `close`, two beats. First the apps-by-phase map again, headed "Each app has its own
walkthrough video". Then the Crucible outro: the large Crucible logo on white with its built-in
caption "Crucible Framework", and no other text.

- `s11-apps` **The apps, again:** "One platform took this exercise from the written plan to the
  network, the live run, the scores and the training after it. Your own plan and teams would
  follow the same path. Each app has its own walkthrough video that shows what else it can do."
- `s11-outro` **Outro:** "Crucible is open source. To run it for your own teams, start with the
  Crucible documentation." (<https://cmu-sei.github.io/crucible/>; spoken as "the Crucible
  documentation", not spelled out.)

---

## What Changed in Version 2.1

- **Hand-offs made audible.** Each step's first line now ties back to the one before
  ("The plan names three teams...", "With the network in code...", "While the teams work...", "On top
  of that background...", "As with the network in Caster..."). Player is introduced once, where the
  launch lands (`s4-player`), and step 5 calls it "this same portal".
- **One line from score to lab.** `s8-summary` says "forty" before step 9 compares it;
  `s9-official` gives the facilitators' reason (a plant system already degraded); `s9-gap` names
  what the SOC missed; `s10-questions` is the lab that traces it.
- **Narration matches the cursor:** Priya's profile and machine (step 6), the waiting ransom-note
  task (`s7-scheduled`), the teams' real answers (`s8-split`), Gallery's own advance
  (`s8-gallery-advance`) and the unread plant reports (`s8-observe`).
- **Opening and close:** the opening leads with the problem and says "open source"; the phase
  line names the five phases instead of counting apps; the close drops "targeted training", adds
  one "your own exercise" line, and the outro says "Crucible is open source" next to the docs.
- **Cut:** `s2-done`. Every other beat ID is unchanged.

## What Changed From Version 1

- **Audience and length.** Version 1 (about 9:10) was a tour for people who would also watch the app
  videos. Version 2 is the handout for mission partners new to Crucible. It runs about 6 minutes, opens each
  step with why it matters, and gives each app one or two moments.
- **Left out as depth** (each app video covers it): Blueprint's contributors, teams and article
  fields; Caster's provider and range files; Alloy's template editor; Player's roles and files;
  GHOSTS's machines page and timelines; Steamfitter's triggers and manual tasks; Gallery's
  archive and search; CITE's dashboard and scoring rubric; the TopoMojo workspace settings;
  Gameboard's enrollment and reports; the MSEL download.
- **Out of the video entirely:** anything the stack can't show working. That means VM lists and
  consoles (Player's Virtual Machines tab, the gamespace's machine list) and the two apps whose
  images aren't published yet. Nothing on screen or in the narration refers to them. Caster
  shows its code and workspaces, and the network build runs on camera in Alloy's launch.
- **Steamfitter's tasks** are shown scheduled and waiting, never running or with results.
- **Added:** the Alloy launch that lands in Player (the hand-off); Gallery's
  move two; the CITE comparison (team, group average, official) as the after-action evidence;
  and a close that sums up the flow and points to the per-app videos before the documentation.

## Free Time

About 3:30 stays free below 10:00. About 50-75 s of it is kept for apps this version leaves
out (Ranger and GraySpace) and for real VMs and consoles. When they're ready, they fit best in
steps 4-5 (a launched range with its consoles in Player) and between steps 6 and 7. Nothing in
this version refers to them.
