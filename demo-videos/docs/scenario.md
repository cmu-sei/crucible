# Scenario: Brightwater Steel Works

All Crucible demo videos use one fictional scenario, so scenes can be reused in the
platform video. The theme is Pittsburgh steel. Every name below is fictional.

## The Incident

**Brightwater Steel Works** is a fictional integrated steel mill on the Monongahela River,
south of Pittsburgh. It is hit by ransomware:

1. The ransomware enters through a phishing email in the **business network**.
2. It spreads to the **engineering workstations**.
3. It reaches the **operational technology (OT) network**: the blast furnace and hot strip
   mill Human Machine Interface (HMI) screens and the process historian.

Operators move the hot strip mill to manual control while responders work.

## The Exercise

The **Allegheny Regional Cyber Response Team** (also fictional) runs a multi-team exercise on
the incident.

### Teams

| Team | Role |
| --- | --- |
| Security Operations Center (SOC) | IT detection and response |
| Plant OT | Control system engineers protecting the furnace and mill lines |
| Incident Command | Decisions, coordination and public statements |

### Moves

| Move | Focus |
| --- | --- |
| 1 | Detection |
| 2 | Containment of the spread into OT |
| 3 | Recovery: restart of the line and public disclosure |

## Seed Users

All fictional. Two participants per team.

| User | Role |
| --- | --- |
| `planner` | Exercise planner |
| `facilitator` | Exercise facilitator |
| `admin` | Administrator |
| `soc-1`, `soc-2` | SOC participants |
| `ot-1`, `ot-2` | Plant OT participants |
| `ic-1`, `ic-2` | Incident Command participants |

## Hosts

The hosts the storyboards name:

| Host | System |
| --- | --- |
| `BF-HMI-01` | Blast furnace HMI |
| `HSM-HMI-02` | Hot strip mill HMI |
| `HIST-01` | Process historian |

More hosts, following the same pattern (check the seed before you use one on camera):

| Host | System |
| --- | --- |
| `ENG-WS-03` | Engineering workstation |
| `ENG-WS-04` | Engineering workstation |
| `OFF-WS-12` | Business network office workstation (phishing entry point) |
| `MAIL-01` | Business network mail server |

## Reusable Scenario Facts

These appear in the app storyboards and should stay consistent across videos.

- **Player view:** "Brightwater Ransomware Exercise", with the teams SOC, Plant OT and
  Incident Command.
- **Caster project:** "Brightwater" (the business network, engineering workstations, and OT
  network with the HMI screens and historian).
- **Steamfitter scenario template:** "Brightwater injects", with tasks such as "drop ransom
  note on `HSM-HMI-02`" and "stop the historian service on `HIST-01`".
- **Gallery collection:** "Brightwater", with the cards **Intel**, **News**, **Social Media**
  and **Plant Reports**. Plant OT gets a team-only article: an operator's report of HMI screens
  going dark. In move 2, a local news story about the mill's line going down reaches Incident
  Command.
- **CITE evaluation:** "Brightwater", with a scoring model whose categories include
  **functional impact**, **information impact**, **safety impact** and **recoverability**.
- **Blueprint MSEL:** "Brightwater Ransomware", injects across three moves.
- **TopoMojo workspace:** "Brightwater HMI forensics".
- **Gameboard game:** "Brightwater Skills Day".
- **GHOSTS groups:** mill office staff, engineers, and control room operators.

## Naming Rule

Names must be clearly fictional. They must not match real companies, mills, or agencies.

## Tone

The videos are a technical demonstration, not a sales pitch. Narration is plain and factual:
it says what the app does and how a person uses it. Use concrete nouns and verbs. No buzzwords
and no superlatives. Words to avoid include "powerful", "seamless", "revolutionary", and
"unlock". The full narration style guide is in
[video-authoring.md](video-authoring.md#narration-style-guide).
