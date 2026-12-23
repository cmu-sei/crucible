# Demo Videos Deploy: Stack, Seed Users, and Extras

This directory holds what you need around the pipeline to record against a Crucible stack. It doesn't hold a Crucible stack of its own. The recorder signs in to an existing Crucible deployment that you point it at with a *stack config*. The format of the stack config is in [`../pipeline/FORMATS.md`](../pipeline/FORMATS.md#9-stack-config), section 9.

| Path | What it is |
| --- | --- |
| `stack/stack.example.yaml` | An example stack config for an existing Crucible deployment |
| `stack/aspire.yaml` | The stack config for the local Aspire stack of [`crucible-development`](https://github.com/cmu-sei/crucible-development) |
| `stack/aspire-setup.py` | Sets up that Aspire stack once: imports the seed users, and connects Gameboard to TopoMojo |
| `stack/seed-users.py` | Writes the nine seed users as a Keycloak partial-import file, at their fixed ids, and their passwords file |
| `stack/grayspace.example.yaml` | An example stack config fragment that adds GraySpace, for the GraySpace video |
| `grayspace/` | Optional: GraySpace in simulation mode, as a Kustomize directory, for the GraySpace video |
| `ghosts/` | GHOSTS from source, as a Docker Compose project beside the Aspire stack, which has no GHOSTS |
| `jobs/tts-gpu.yaml`, `jobs/tts-service.yaml` | Optional: the Graphics Processing Unit (GPU) narration server as a Kubernetes Job and Service |

Files you create from the examples (`stack/stack.yaml`, `stack/grayspace.yaml`, `stack/passwords.yaml`, and `stack/seed-users.json`) are in `../.gitignore`. Never commit them.

## Point the Recorder at a Crucible Stack

Any Crucible deployment works if your machine can reach it and you can add users to its Keycloak realm. A test or development deployment is best, because the seed deletes and re-creates its own objects in each app. It leaves other people's data alone, such as their Alloy events and GHOSTS machines, but scenes can still show that data on camera. The [Crucible installation guide](https://cmu-sei.github.io/crucible/install/) and the Helm charts in [cmu-sei/helm-charts](https://github.com/cmu-sei/helm-charts) describe how to deploy one.

1. Copy the example and edit it:

    ```bash
    cd demo-videos
    cp deploy/stack/stack.example.yaml deploy/stack/stack.yaml
    ```

    - Replace every `crucible.example.com` URL with your own. `base_url` is where the app's UI answers, and `vars.api_url` is the base of its API.
    - Set `keycloak.url` and `keycloak.realm` to your Keycloak and realm. Use the URL the browser lands on to sign in: the recorder types passwords only into a form under it, on that realm's pages (`/realms/<realm>/`).
    - Set each app's `client` to the OIDC client its UI uses.
    - Delete the apps you don't have. A video that needs a missing app fails at its first scene on that app.

2. Point the pipeline at it, in every shell you record or seed from:

    ```bash
    export DEMO_VIDEOS_STACK_CONFIG=$PWD/deploy/stack/stack.yaml
    ```

### What the Stack Needs

- **Direct access grants.** The seed signs in to each app's API with a Keycloak password grant, through the client and scope its module names (`CLIENT` and `SCOPE` in `seed/<app>.py`, for example `gallery.ui` and `openid gallery`). Turn on **Direct access grants** for those clients, or set `vars.seed_client` and `vars.seed_scope` for the app in your stack config to a client and scope that allow it.
- **The seed users, at their fixed ids.** The seed refers to users by their Keycloak ids, so the users must have exactly the ids `seed/ids.py` computes. Create them with `seed-users.py` (next section).
- **Administrator rights for `admin`.** The seed runs as `admin`, which needs administrator rights in every app it seeds. `seed-users.py` gives `admin` the realm role `Administrator`, and `planner` and `facilitator` the realm role `Content Developer`. If your apps don't map those realm roles to their own roles, grant the rights in each app's administration pages.
- **Player's Virtual Machines application template.** The Player seed adds Player's built-in "Virtual Machines" application to its view. If your Player has it under another id, set `apps.player.vars.vm_template_id` ([`../seed/README.md`](../seed/README.md)).
- **Optional Proxmox.** The Caster video's real VMs and the Player video's `vms` scene need a Proxmox cluster behind Caster. Without one, the seed skips those parts and the rest of the videos still record. [`../seed/README.md`](../seed/README.md), "Proxmox", lists what to set up.

Plain HTTP stacks work too: list each HTTP origin under `chromium.insecure_origins_as_secure`, so the apps' OIDC sign-in works in Chromium.

### Create the Seed Users

`seed-users.py` writes a Keycloak partial-import file with the nine seed users (`admin`, `planner`, `facilitator`, `soc-1`, `soc-2`, `ot-1`, `ot-2`, `ic-1`, and `ic-2`), the realm roles `Administrator` and `Content Developer`, and the groups SOC, Plant OT, Incident Command, and White Cell. All the names are fictional, and the email addresses use the reserved `.example` domain.

1. Write the import file and the passwords file. Each password comes from `$DEMO_VIDEOS_PASSWORD_<USER>` (for example `$DEMO_VIDEOS_PASSWORD_SOC_1`) if you set it, else from `passwords.yaml`, else the script makes a random one and adds it to `passwords.yaml`:

    ```bash
    cd demo-videos
    uv run --project pipeline python deploy/stack/seed-users.py \
        --passwords deploy/stack/passwords.yaml --out deploy/stack/seed-users.json
    ```

2. Import `deploy/stack/seed-users.json` into your realm: in the Keycloak admin console, open the realm, then **Realm settings** > **Action** > **Partial import**. With Keycloak's `kcadm.sh`, run `kcadm.sh create partialImport -r crucible -f deploy/stack/seed-users.json`.
3. Delete `deploy/stack/seed-users.json`. It holds the passwords.
4. Check the ids. The import skips a user whose username already exists, and keeps that user's old id. `python3 deploy/stack/seed-users.py --list` prints each user's required id; compare it with Keycloak's. Delete a user with the wrong id and import again.

The stack config's `users.passwords_file: passwords.yaml` is relative to the stack config file, so the recorder and the seed find the same passwords.

### Seed the Stack

The Brightwater scenario data goes in through each app's API ([`../seed/README.md`](../seed/README.md)):

```bash
cd demo-videos/pipeline
uv run demo-videos seed --list           # the apps with a seed module
uv run demo-videos seed --app gallery    # one app; repeat --app for more
uv run demo-videos seed                  # every app in the stack config
```

A second run reports 0 changes. `demo-videos render` and `demo-videos recut` seed each video's apps with `--reset` before they record, so you don't need to seed by hand before a render.

## Record on the Aspire Development Stack

The [`crucible-development`](https://github.com/cmu-sei/crucible-development) dev container runs every Crucible app on your machine, orchestrated by .NET Aspire. `stack/aspire.yaml` is a ready stack config for it. Its URLs are the AppHost's `localhost` ports. The seed adds the Brightwater users and content next to the AppHost's own realm, clients, and sample data.

1. Start the AppHost with the apps the videos use. Inside the dev container, run this from the `crucible-development` checkout. Each app's user interface runs in production mode, as in the published videos:

    ```bash
    export Launch__AddAllApplications=false
    i=0; for app in Player Caster Alloy Steamfitter TopoMojo Gameboard Blueprint Cite Gallery; do
        export Launch__Prod__$i=$app; i=$((i + 1))
    done
    aspire start --non-interactive --apphost Crucible.AppHost/Crucible.AppHost.csproj
    ```

2. Run the setup once, then restart Gameboard so it reads its new settings:

    ```bash
    cd demo-videos/pipeline
    uv run python ../deploy/stack/aspire-setup.py
    aspire resource gameboard restart --apphost /workspaces/crucible-development/Crucible.AppHost/Crucible.AppHost.csproj
    ```

    `aspire-setup.py` writes `stack/passwords.yaml` and imports the seed users into the `crucible` realm. It signs in as Keycloak's bootstrap admin (`$KEYCLOAK_ADMIN_USER` and `$KEYCLOAK_ADMIN_PASSWORD`, default `admin`/`admin`). It also gives a TopoMojo user an API key, and writes that key into Gameboard's `appsettings.Development.json`, which git ignores. Without the key, Gameboard can't start challenges here. A second run changes nothing.

3. Export the stack config, then seed and record as usual:

    ```bash
    export DEMO_VIDEOS_STACK_CONFIG=$PWD/../deploy/stack/aspire.yaml
    uv run demo-videos seed
    ```

What `aspire.yaml` changes from a regular stack:

- **Usernames.** The realm already has a user `admin`, so the seed user `admin` is the Keycloak user `exercise-admin` (`users.usernames`). It keeps its fixed id, and it still appears on camera as Exercise Admin.
- **TLS.** Keycloak uses a self-signed certificate on `https://localhost:8443`. `keycloak.verify_tls: false` and the Chromium flag `--ignore-certificate-errors` accept it. Use these settings only for a stack on your own machine; for another stack, set `keycloak.ca_file` instead.
- **Seed clients.** The realm's UI clients don't allow password grants, so Player, Alloy, and Steamfitter seed through their API clients (`vars.seed_client` and `vars.seed_scope`).
- **Terraform.** Caster defaults to Terraform 0.12 here, which can't read the seed's provider sources. `apps.caster.vars.terraform_version` sets 1.17.2 on the seeded projects' top-level directories, and their workspaces inherit it.

Things to check before you record:

- **Fresh UI builds.** In production mode, a UI serves its last build in `dist/` and doesn't rebuild on restart. If the UI repository has new commits, move its `dist/` directory aside and restart its Aspire resource, so the footage shows the current code.
- **Other data in the stack.** Scenes find their own objects by name, so the AppHost's sample data and any test leftovers don't break them. They can still show on camera, for example in user lists and the Gameboard game list. Gameboard scenes search for the seeded game when the list has other games.
- **No Proxmox.** The AppHost has no Proxmox cluster for Caster, so the seed skips the real demo VMs (see [What the Stack Needs](#what-the-stack-needs)).

### GHOSTS on the Aspire Stack

The AppHost has no GHOSTS, and GHOSTS's own AppHost (`src/apphost` in the GHOSTS repository) also starts other services, such as Grafana, on ports the Aspire stack already uses. `ghosts/ghosts.sh` runs only what the GHOSTS videos and the Crucible Framework video's GHOSTS scenes need, from a GHOSTS checkout, as the Docker Compose project `ghosts-demo-videos` (`ghosts/compose.yaml`): PostgreSQL with its own volume, the API, and the UI.

| What | URL |
| --- | --- |
| UI | `http://localhost:4222` (it forwards `/api` to the API) |
| API | `http://localhost:5010` (Swagger at `/swagger`) |

These are `apps.ghosts` in `stack/aspire.yaml`. GHOSTS runs without sign-in, its default, so every caller is an administrator, and the stack config has `client: null`. For that reason both ports listen on `127.0.0.1` only, so other machines can't reach them.

1. Build the API and the UI from a GHOSTS checkout. This needs the .NET version that the API targets (`TargetFramework` in `src/Ghosts.Api/Ghosts.Api.csproj`) and Node.js 22 or later. The build runs on your machine, not in GHOSTS's container builds, so it works behind a proxy that your machine trusts. It writes to `$GHOSTS_BUILD` (default `~/.cache/demo-videos-ghosts`). In the checkout, it only adds the API's `bin/` and `obj/` directories, which git ignores:

    ```bash
    cd demo-videos
    git clone https://github.com/cmu-sei/GHOSTS.git <dir>
    GHOSTS_SRC=<dir> deploy/ghosts/ghosts.sh build
    ```

2. Start it, then seed it:

    ```bash
    deploy/ghosts/ghosts.sh up          # waits until the API answers
    cd pipeline
    DEMO_VIDEOS_STACK_CONFIG=$PWD/../deploy/stack/aspire.yaml uv run demo-videos seed --app ghosts
    ```

    The first seed adds the Brightwater machines, groups, and NPCs. This GHOSTS loads none of GHOSTS's own demo data (`ApplicationSettings__SeedDemoData` is `false` in `compose.yaml`). The seed leaves every other machine, group, NPC, and saved timeline alone and logs them, so on a GHOSTS that has demo data (such as the machine WS-SOC-01) or other people's objects, they can show on camera: record on this one. A second run reports 0 changes.

    The setting only keeps demo data out of a new database. A database volume that GHOSTS first started on before `compose.yaml` set `SeedDemoData` to `false` still has GHOSTS's demo machines and NPCs, and the seed leaves them, so the clean data needs a fresh GHOSTS database. When nothing in it needs to be kept, run `deploy/ghosts/ghosts.sh reset`. It stops the containers and deletes the Compose project's volume `ghosts-demo-videos_postgres-data`, with every machine, group, NPC, and saved timeline in it. Then run `ghosts.sh up` and seed again.

3. When you're done, run `deploy/ghosts/ghosts.sh down`. It stops and removes the containers and keeps the database. `ghosts.sh reset` deletes the database as well. `ghosts.sh status` shows the containers and whether the API and the UI answer, and `ghosts.sh logs` follows the API's log.

To record a newer GHOSTS, pull the checkout, run `ghosts.sh build` again, and restart the containers with `ghosts.sh down` and `ghosts.sh up`. The footer shows the commit of each build.

## GraySpace

The GraySpace video records GraySpace in simulation mode, which isn't part of a Crucible deployment. `grayspace/` runs it on any Kubernetes cluster:

```bash
cd demo-videos
deploy/grayspace/make-secrets.sh <namespace>        # the Secret grayspace-settings, random values
kubectl -n <namespace> apply -k deploy/grayspace/
kubectl -n <namespace> port-forward svc/grayspace 8088:80
```

Then copy `stack/grayspace.example.yaml` to `stack/grayspace.yaml`, export `GRAYSPACE_API_TOKEN` and `GRAYSPACE_SEED_PASSWORD` (`make-secrets.sh` shows how to read them), and merge the fragment into your stack config:

```bash
uv run --project pipeline demo-videos stack-merge --out /tmp/stack.yaml \
    deploy/stack/stack.yaml deploy/stack/grayspace.yaml
export DEMO_VIDEOS_STACK_CONFIG=/tmp/stack.yaml
```

`grayspace/render.sh` re-renders `grayspace/chart.yaml` from the public [GraySpace Helm chart](https://github.com/cmu-sei/helm-charts); run it only to move to a new chart version.

## GPU Options

The pipeline runs on CPU by default: Kokoro text to speech on CPU torch, `libx264` for every encode, and Chromium with `--disable-gpu`. A GPU is never required. One GPU option exists, for narration only.

### GPU Narration Server

`../pipeline/demo_videos/tts/kokoro_server.py` serves Kokoro over HTTP from an NVIDIA GPU, with Compute Unified Device Architecture (CUDA) torch. When `DEMO_VIDEOS_TTS_URL` is set and the server answers for the voice's model, `demo-videos narrate` (and `render` and `recut`) synthesize each beat there. When it doesn't answer, or a request fails, narration falls back to CPU for the rest of the run. The audio lengths match CPU within a few milliseconds, but the samples aren't bit-identical, and the narration cache key doesn't depend on the device.

- **On a GPU host.** On Linux with an NVIDIA GPU and driver, run `pipeline/bin/tts-gpu-start.sh` from a checkout. It installs a CUDA Kokoro virtual environment (the pinned versions, with torch from the CUDA index `$TTS_TORCH_INDEX`, default `cu126`) and serves on port `$TTS_PORT` (8080). It exits after `$TTS_IDLE_S` seconds without requests; set it high on a host of your own.
- **On Kubernetes.** `jobs/tts-gpu.yaml` is a short-lived Job that clones this repository and runs the same script. It requests one `nvidia.com/gpu` and tolerates the `nvidia.com/gpu` taint; adjust that to your cluster. It exits 15 minutes after its last request:

    ```bash
    kubectl -n <namespace> create -f deploy/jobs/tts-gpu.yaml
    kubectl -n <namespace> apply -f deploy/jobs/tts-service.yaml
    kubectl -n <namespace> port-forward svc/demo-videos-tts 8080:8080
    ```

Then point a narration at it:

```bash
export DEMO_VIDEOS_TTS_URL=http://localhost:8080
uv run demo-videos narrate --video <id>
```

The narrator logs `kokoro: synthesizing on http://localhost:8080 (cuda, <GPU name>)` when it uses the server. Unset `DEMO_VIDEOS_TTS_URL` to go back to CPU only.

### Not GPU Options

- **Encoding.** Takes, slides, and the final MP4 use `libx264` on CPU (`capture.py`, `slides.py`, and `assemble.py`). There is no hardware-encoder option, and the output format in `FORMATS.md` section 8 assumes x264.
- **Chromium.** The recorder always passes `--disable-gpu` (`browser.py`), because the capture runs on a virtual X display. Don't add GPU flags through `chromium.flags`.
