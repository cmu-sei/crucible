# Seed Data for the Demo Videos

The seed puts fixed demo data, the Brightwater scenario (`docs/scenario.md`), into the apps of a Crucible stack, so every recording starts from the same state. `demo-videos seed` loads it through each app's own API, signed in as the seed user `admin`.

```bash
demo-videos seed                          # every app that has a module here and is in the stack config
demo-videos seed --app gallery            # one app (repeatable)
demo-videos seed --app gallery --reset    # delete the app's seeded objects, then seed again
demo-videos seed --list                   # the apps with a module
demo-videos seed --json results.json      # also write the per-app results
```

Run it from the `demo-videos/` directory, with `DEMO_VIDEOS_STACK_CONFIG` (or `--stack-config`) pointing at your stack config (`deploy/README.md`). Every line of output names the app and what changed:

```text
seed gallery: ~ exhibit 'Brightwater Ransomware Exercise': currentMove 2 -> 1, currentInject 0 -> 1
seed gallery: OK: 1 change(s): 0 created, 1 updated, 0 deleted, 79 unchanged (0.3 s)
demo-videos seed: OK: 1 change(s) in total; gallery ok (1 change(s))
```

With no `--app`, it seeds only the modules whose app is in the stack config (a module's `STACK_APP`, else its name: `caster_proxmox` and `player_vms` seed through `caster`), and logs each one it skips. Neither `stack.example.yaml` nor `aspire.yaml` has GraySpace, so a plain run skips `grayspace`. An app you name with `--app` is never skipped: when the stack config doesn't have it, its seed fails with `the stack config has no app`.

The exit code is 0 when every app succeeded, 1 when one failed (the others still run), and 2 for usage errors, such as an unknown app or a bad stack config.

## Before You Seed

The seed needs these from your stack. `deploy/README.md` has the full steps.

- **A stack config** that lists each app's UI `base_url`, its OIDC `client`, and its API as `vars.api_url`. Without `api_url`, the seed guesses the API from the UI host by adding `-api` to its first label.
- **The seed users in Keycloak, at their fixed ids.** Every app's data refers to users by their Keycloak id (the `sub` of their tokens), so the nine seed users must exist with exactly the ids `ids.user_id()` computes. `deploy/stack/seed-users.py` writes them as a Keycloak partial import.
- **`admin` is an administrator in every app.** The seed signs in as `admin`, and creates users, teams, and roles for the others.
- **Direct access grants.** Tokens come from Keycloak's password grant as `admin`, with each module's `CLIENT` and `SCOPE` (for example `gallery.ui` and `openid gallery`). Turn on direct access grants for those clients.
- **Passwords** come from `$DEMO_VIDEOS_PASSWORD_<USER>` (for example `$DEMO_VIDEOS_PASSWORD_ADMIN`) or from the stack config's `users.passwords_file`, never from git.

## What the Seed Creates

The exercise teams are the Security Operations Center (SOC), Plant OT, and Incident Command. VMs on Proxmox are named by a Virtual Machine Identifier (VMID).

| App | Module | Objects |
| --- | --- | --- |
| Gallery | `gallery.py` | Collection "Brightwater Steel Works ransomware" with the cards Intel, News, Social Media, and Plant Reports, and 13 articles over moves 0-2 on 17 Nov 2026. Exhibit "Brightwater Ransomware Exercise" at **move 1, inject 1**, with the teams SOC, Plant OT, and Incident Command. Plant OT and Incident Command each get one article of their own in move 2. Users for every seed user; `planner` manages the collection and exhibit, and `facilitator` manages the exhibit, observes the collection, and is an exhibit observer on Incident Command. |
| Caster | `caster.py` (+ `caster/demo-vms/`) | Projects "Brightwater Exercise Network" (on camera: illustrative Terraform in `exercise-network` and `team-network`, never planned, plus the real root directory `demo-vms`, which clones two VMs on Proxmox and registers them in Player) and "Brightwater" (Alloy's null-resource `team-range`). Assigns the Environment Sets "Proxmox" and "Player" to "Brightwater Exercise Network" when Caster has them, and logs a warning when it doesn't. `reset()` destroys a workspace's real VMs with a Caster destroy run before it empties state or deletes anything, with an optional Proxmox backstop (see [Proxmox](#proxmox)). |
| Caster (Proxmox demo) | `caster_proxmox.py` | Optional. Project "Proxmox demo" with the directory `alpine-vm` (`caster/alpine-vm/`) and the workspace `demo`, whose `terraform.auto.tfvars` is created once and then left alone, except for the retired placeholder Secure Shell (SSH) key (see [Proxmox](#proxmox)). Assigns the Environment Sets and the inventory connection `proxmox` to it, and warns about every other project and project group but "Brightwater Exercise Network" that has a set. In no video's `seed:` list. |
| Player VMs (via Caster) | `player_vms.py` | Optional. The Player video's real VMs: in "Proxmox demo", the directory `player-vms` and the workspace `player`, which makes `pl-demo-desktop` (VMID 12201) and `pl-demo-server` (12202) and registers them on the SOC team. Every run plans and applies it through Caster unless the state already has both VMs and both registrations. The Player video's seed stage runs it too, without reset (`demo-videos seed --ensure player_vms`). |
| Alloy | `alloy.py` | Event template "Brightwater SOC practice range" (fixed id, published, 4 hours) that links the Player view template, the Caster directory `team-range`, and the Steamfitter template "Brightwater injects". Alloy users for every seed user. Every run ends and deletes the events of this template and of the templates the Alloy video makes on camera, and no other event. Then it deletes what those launches left in the other apps, and the template the Alloy video clones on camera. |
| Player | `player.py` | View "Brightwater Ransomware Exercise" with the teams SOC, Plant OT, and Incident Command (team role View Member) and Exercise Control (Observer, the facilitator's primary team). Four applications: Gallery and CITE on every team, Virtual Machines on SOC, Plant OT, and Exercise Control, and `SOC Runbook` (an outside link) on SOC and Exercise Control. Every run deletes the view the Player video creates on camera. |
| Steamfitter | `steamfitter.py` | Scenario template "Brightwater injects" (8 hours) with five tasks, and the scenario "Brightwater injects - exercise day" from it, on the Player view. Steamfitter picks its own ids, so the seed matches objects by name. |
| TopoMojo | `topomojo.py` | Workspace "Brightwater HMI forensics" (fixed id; HMI is a Human Machine Interface (HMI) in the story), imported once through the admin upload, then kept in line through the API. Three linked VM templates on the network `ot-lan`, a markdown document, and a challenge with two variants of the same three questions. `planner` is the workspace manager. |
| Blueprint | `blueprint.py` | MSEL "Brightwater Ransomware" (fixed id), Approved, with Player, Gallery, and CITE turned on for the push. A contributing unit, four teams, four outside organizations, moves 0 to 3, data fields, cards, a CITE scoring model, Player tabs, and ten injects. Every run removes a push and anything named "Brightwater Ransomware" that a push left in Player, Gallery, or CITE. |
| CITE | `cite.py` | The evaluation "Brightwater Ransomware Exercise" at **move 1** of moves 1-3, its scoring model "Brightwater incident impact" (four categories, 0 to 100 points a move), the three response teams and Exercise Control (where `facilitator` is the Official Scorer), and each team's actions and duties per move. In move 1, Plant OT and Incident Command have submitted and the official score is in; the SOC team's score is open, for the video to submit on camera. |
| Gameboard | `gameboard.py` | Sponsors for every user, the game "Brightwater Skills Day" with its challenges from TopoMojo (three small workspaces only Gameboard uses, plus the TopoMojo seed's workspace), and five competing teams that have already played, so the scoreboard has scores. |
| GHOSTS | `ghosts.py` | Ten machines (fixed ids) with a day of activity on 17 Nov 2026, three groups, three saved timelines, and ten NPC personas. GHOSTS has no sign-in (`CLIENT = None`). GHOSTS can't update a machine, so the seed creates machines once and never deletes them. It prunes only its own leftovers, found by its ids, its domain `brightwater-steel.example`, and its names, and leaves every other machine, NPC, group, and saved timeline alone. |
| GraySpace | `grayspace.py` | Not a Crucible app: GraySpace in simulation mode, through its API with a service token. See [GraySpace](#grayspace). |

Users and teams, for every app that has them (`ids.USERS`, `ids.TEAMS`):

| Team | Short Name | Members |
| --- | --- | --- |
| SOC | SOC | `soc-1`, `soc-2` |
| Plant OT | OT | `ot-1`, `ot-2` |
| Incident Command | IC | `ic-1`, `ic-2` |

`admin`, `planner`, and `facilitator` are on no team. Each app gives them the rights their role needs.

## API and Tokens

The API's URL is `apps.<app>.vars.api_url` in the stack config. Tokens come from Keycloak's password grant as `admin`, with the module's `CLIENT` and `SCOPE`. A deployment that names things differently can override them in the stack config, per app:

| Stack Config Key | What It Overrides |
| --- | --- |
| `apps.<app>.vars.seed_client` | The OIDC client the seed signs in with (default: the module's `CLIENT`, such as `player.ui`) |
| `apps.<app>.vars.seed_scope` | The scope it asks for (default: the module's `SCOPE`, such as `openid player`) |
| `apps.player.vars.vm_template_id` | The id of Player's "Virtual Machines" application template (default: `player.VM_TEMPLATE`) |
| `apps.caster.vars.terraform_version` | The Terraform version of the seeded projects' top-level directories, which their workspaces inherit (default: Caster's default version) |

A module with `CLIENT = None`, such as GHOSTS, gets no token whatever the config says. The `<app>` is the module's stack app: `STACK_APP` if the module sets one, else its name.

## Proxmox

The Caster video's `run` scene, and the Player video's `vms` scene, use real VMs on Proxmox. This part is optional: without it, `caster_proxmox` and `player_vms` log `no Caster Environment Set 'Proxmox': ... skipped` and succeed, and `caster` still seeds every project, file, and workspace. Only those two scenes then can't be recorded.

To set it up, create these in your Caster:

- **An Environment Set named `Proxmox`** with the `bpg/proxmox` provider's variables: `PROXMOX_VE_ENDPOINT`, `PROXMOX_VE_API_TOKEN` (`<token_id>=<token_secret>`, marked secret), and `PROXMOX_VE_INSECURE`.
- **An Environment Set named `Player`** with the `cmu-sei/crucible` provider's settings: Player's API URLs and a service user's sign-in, so that runs can register VMs in Player.
- **An inventory connection named `proxmox`** to the same Proxmox.

The seed assigns both sets to the projects that need them. Caster can't seed assignments itself. The seed never takes a set off another project or project group, because on a shared Caster those may need it. Instead, it logs a warning that names each one, since its runs get the Proxmox token or the Player service user's password. In Caster, take the set off any project that shouldn't have it.

The `demo-vms` files clone two templates, which you build yourself:

- an Ubuntu Desktop template (variable `desktop_template`, default VMID 12901);
- an Alpine server template (variable `server_template`, default VMID 12900).

Both need `cloud-init` and `qemu-guest-agent` installed and an empty Cloud-Init drive. Set `node`, `pool`, `datastore`, `bridge`, and the templates' VMID values in `seed/caster/demo-vms/variables.tf` (or `caster/alpine-vm/variables.tf`) to match your Proxmox. The seed's VMs use the VMID blocks 12100-12199 (`bw-demo-*`, the Caster video) and 12200-12299 (`pl-demo-*`, the Player video). These blocks are for one stack per Proxmox cluster. The seed adopts any VM that has the seed's name and VMID, so two stacks that share a cluster must use different VMID values. Set them in `variables.tf`: `vm_ids` in `seed/caster/demo-vms/variables.tf` for the Caster video. For the Player video, which sets its own in a workspace file, change `VM_IDS` in `seed/player_vms.py`. Move the blocks to match (`DEMO_VMIDS` in `seed/caster.py`, `VMIDS` in `seed/player_vms.py`), because the backstop only deletes VMs inside them.

**The retired placeholder key.** Earlier seeds gave the VMs an all-zero ed25519 key as the placeholder SSH key, and anyone can forge signatures for that key. The placeholder is now a real key whose private key was discarded. The seed puts it in `seed/caster/demo-vms/variables.tf` on every run. In the Proxmox demo's `terraform.auto.tfvars`, the seed replaces only the old key, keeps your other settings and any key of your own, and logs `retired placeholder SSH key replaced`. A VM that was made with the old key keeps it, because cloud-init sets the key when it makes the VM. In Caster, apply the VM's workspace again. If the VM still has the old key, destroy the workspace's resources and apply it again.

**The backstop (optional).** When a Caster destroy fails, the seed can delete its own VMs through the Proxmox API. Set `PROXMOX_CREDENTIALS_DIR` to a directory with one file per key: `url`, `token` (`<token_id>=<token_secret>`), `node`, `pool`, and `ca.crt` (the Proxmox CA, for TLS). Without it, the backstop is skipped. It only ever deletes VMs in the seed's VMID blocks whose names have the seed's prefixes, never a template.

## GraySpace

`seed/grayspace.py` seeds the one app outside the Crucible stack: GraySpace in simulation mode, for the GraySpace video. `deploy/grayspace/` runs one in Kubernetes, and `deploy/stack/grayspace.example.yaml` is the stack config fragment that points the recorder at it (merge it with `demo-videos stack-merge`). It runs the same way (`demo-videos seed --app grayspace [--reset]`), but:

- **API and token.** The seed calls GraySpace's API at `apps.grayspace.vars.api_url` with the service token from `$GRAYSPACE_API_TOKEN`. If that isn't set, it reads the file `GRAYSPACE_API_TOKEN` in `apps.grayspace.vars.secrets_dir`, when the fragment names that directory.
- **Sign-in.** GraySpace has its own local accounts, `admin` and `builder`, with one password: `$GRAYSPACE_SEED_PASSWORD` (or the file of that name in `secrets_dir`). Scenes sign in with `sign_in(page, stack, user, path)` in `setup()`, not with `login:`.

The starting state:

| Deployment | What the Scenes Find | For |
| --- | --- | --- |
| `net1` "Brightwater exercise" | The bootstrap deployment, with its core live, no tracked change, and no router stopped. The enclave spec `brightwater` and one ready instance of it, `bw` | The map, router panel, enclave site, instance view, core services, failure, and recovery |
| `bwr` "Brightwater rehearsal" | Empty: no core, no draft, and no instance. Only the `brightwater` spec is stored, so the wizard's Enclaves step lists it | The build wizard |

`builder` has build access to both. The wizard needs a deployment with nothing deployed, while the map scenes need a live core with the enclave, so there are two. Enclave specs and instances that aren't in the seed are deleted from both, and other deployments are left alone. A run that finds `bwr` used deletes it and creates it again.

The enclave `brightwater` is the mill's business site, with a public segment (web, mail, and remote access portal hosts) and an office network (a file server and four GHOSTS desktops), plus a news website on the simulated internet. All names are fictional. GraySpace only accepts domains under a top-level domain its core serves, so the two domains are invented `.com` names that weren't registered when the seed was written.

`reset()` destroys every instance in `net1`, deletes its enclave specs, discards its core changes, starts its routers, and deletes `bwr`. `seed()` then builds it all again in about 25 seconds. Scene helpers: `reset_wizard()`, `reset_core()`, and `sign_in()`.

## How It Works

- **Fixed ids.** Every object gets `ids.seed_id(app, kind, key, ...)`: a UUIDv5 of `app/kind/key` in a fixed namespace. Keys are stable names, not display text, so renaming a headline keeps its id. Users get Keycloak's ids (`ids.user_id()`). Never change the namespace or an existing key: the objects already in the databases would be orphaned.
- **Idempotent.** A module declares each object with `s.ensure(...)`. The framework compares it with what the API has (`core.same`), then creates it, updates it, or leaves it alone, and counts which. A second run reports **0 changes**.
- **Owned containers.** Inside the containers a module seeds (Gallery's collection and exhibit, Player's view), the seed deletes objects that aren't in the seed (`s.prune`), such as an article a scene created on camera. Everything outside them is left alone, except leftovers that a module recognizes as the seed's or a recording's by their ids and names, such as an Alloy event of a seeded template or a GHOSTS machine with a seed id.
- **Reset.** `--reset` runs the module's `reset()`, which deletes the seeded objects (normally the top-level containers, which the apps cascade), then `seed()`. Use it for state a normal run doesn't restore, such as the participants' read and unread marks in Gallery.
- **Cross-app references** use the shared constants in `ids.py` (`GALLERY_EXHIBIT`, `PLAYER_VIEW`, and others) where they can. Some modules look up another app's objects by name instead, so they must run after that app: Alloy after Player, Caster, and Steamfitter (a Steamfitter reset gives its template a new id), Gameboard after TopoMojo, and Blueprint after Player, Gallery, and CITE (`SEED_AFTER` in `pipeline/demo_videos/seeding.py`). `demo-videos seed` with no `--app` runs every app in that order, and otherwise in alphabetical order.

Files: `__init__.py` (the registry, `Session`, `run`, `client_scope`), `core.py` (HTTP, tokens, `AppSeed` with `ensure`, `delete`, and `prune`, change counting), `ids.py` (ids, users, and teams), and one module per app. The pipeline side is `pipeline/demo_videos/seeding.py` (the command line, the content hash, and the helpers for scenes). The tests are `pipeline/tests/test_seed*.py`, which use in-memory fakes of the APIs, and `test_seed_live.py` (marked `live`).

## In the Pipeline

- **The video manifest** declares the apps a video needs: `seed: [gallery, player]`. `demo-videos validate` checks that each has a module here, with no duplicates.
- **Content hash.** A video with `seed:` hashes `seed/__init__.py`, `core.py`, `ids.py`, and each listed app's `seed/<app>.py` (plus a `seed/<app>/` data directory, if there is one). A change to one app's seed renders again only the videos that list it.
- **Rendering.** `demo-videos render` runs `demo-videos seed --reset --app <app>...` as the first stage (`seed`) of every video with `seed:`, so each render records from the seeded starting state. If it fails, that video's build fails at stage `seed`, and the other videos still render.

## Scenes That Change State

A scene that changes seeded state (advancing the move, editing an article) or creates something on camera must leave the next take the same starting point. Its `setup()` runs off camera, after sign-in and the first page load, and resets through the seed:

```python
from demo_videos import seeding

def setup(demo, vars):
    gallery = seeding.module("gallery")
    s = seeding.app(vars["stack"], "gallery")       # an AppSeed, signed in as admin
    gallery.set_move(s)                             # back to move 1, inject 1
    gallery.delete_article(s, "Shift change at the melt shop")   # a leftover from the last take
    # or everything, read marks included:  seeding.reset(vars["stack"], "gallery")
    demo.page.reload()                              # the page loaded before setup ran
```

Objects that a scene creates on camera use names that **aren't in the seed**: `delete_article()` refuses a seeded name. A full seed run also deletes them, because they are inside a seeded container.

## Add an App's Seed

1. **Read the API** from the app's Swagger document (for example `<api_url>/swagger/v1/swagger.json`; some apps serve it under `/api/swagger/`). The app's source settles what Swagger doesn't: which ids the client may choose, cascades, built-in role ids, and how the UI picks what to show.
2. **Create `seed/<app>.py`.** The filename is the app name, the same as `app:` in the video manifest. It needs:

   ```python
   """What it creates, and what reset() deletes."""
   from . import ids
   from .core import AppSeed

   CLIENT = "cite.ui"              # a public client with direct-grant sign-in
   SCOPE = "openid cite"           # the API's audience scope
   # STACK_APP = "vm"              # only if the stack config names the app differently

   EVALUATION_ID = ids.seed_id("cite", "evaluation", "brightwater")

   def seed(s: AppSeed) -> None:
       s.ensure_by_id("evaluation", "'Brightwater'",
                      {"id": EVALUATION_ID, "description": "Brightwater"},
                      path=f"/api/evaluations/{EVALUATION_ID}", create="/api/evaluations")
       have = {x["id"]: x for x in s.api.get(f"/api/evaluations/{EVALUATION_ID}/teams") or []}
       for key, (name, short, members) in ids.TEAMS.items():
           tid = ids.seed_id("cite", "team", key)
           s.ensure("team", name, {"id": tid, "name": name, "evaluationId": EVALUATION_ID},
                    existing=have.get(tid), create="/api/teams", update=f"/api/teams/{tid}")
       s.prune("team", have.values(), [ids.seed_id("cite", "team", k) for k in ids.TEAMS],
               "/api/teams/{id}")

   def reset(s: AppSeed) -> None:
       s.delete("evaluation", "'Brightwater'", f"/api/evaluations/{EVALUATION_ID}")
   ```

   The endpoints above are an illustration; take the real ones from the app's Swagger.

   - `s.ensure_by_id(kind, label, body, path=..., create=...)` is for objects whose id the client picks: it reads `path` (404 means missing), posts to `create`, and puts to `path` when they differ. With `update=False`, it deletes and recreates instead.
   - `s.ensure(kind, label, body, existing=..., create=..., update=...)` is the general case. Prefer it with one list call per container, which is faster than a read per object. Use `compare=[...]` when the API's answer leaves out or rewrites fields you send, and `recreate=path` for link objects that have no update.
   - For objects whose ids the server picks, match the existing object by a natural key (name, user) and pass it as `existing`.
   - `s.prune(kind, items, keep_ids, "/api/things/{id}")` deletes leftovers inside your own containers. Never prune anything outside them.
   - `s.ui_url("<app>")` gives another app's UI base URL, for links between apps.
   - Put ids another app needs into `ids.py`, next to `GALLERY_EXHIBIT`.
   - Headlines, names, and text appear on camera: they must be fictional (`docs/scenario.md`), believable, and short.

3. **Add scene helpers** that its video needs, as functions that take an `AppSeed` (`set_move()` and `delete_article()` in `gallery.py`).
4. **Test it.** Add the module's content checks to `pipeline/tests/test_seed.py`: unique ids, the storyboard's facts, and a run against `FakeStack` (extend its routes) that shows the second run makes 0 changes. Then run it against your stack: seed twice (the second run must report 0 changes), then `--reset`, then once more (0 again):

   ```bash
   DEMO_VIDEOS_STACK_CONFIG=deploy/stack/stack.yaml \
     uv run --project pipeline pytest pipeline/tests/test_seed_live.py -m live
   ```

5. **Use it:** add the app to the video's `seed:` list, and run `demo-videos validate`.
