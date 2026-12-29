# GraySpace: A Simulated Internet for the Range

Target length: about 4-5 minutes. The video is `videos/grayspace/`. It records GraySpace in
simulation mode: the seed and the stack it needs are in `seed/README.md`, "GraySpace".

GraySpace is not a Crucible app: it **works alongside** Crucible. Its entry slate says so
(`slides/entry-alongside.html`), and the title card shows its own mark beside the Crucible
kicker. It runs the full shipped core, `grayspace/2026.11` at scope `full` (134 routers in 15
Internet Service Providers (ISP)), with its real provider and Domain Name System (DNS)
operator names; the enclave, host, and domain names are fictional.

## Title Card

- Entry slate: "**GraySpace** works alongside the Crucible framework".
- Title: **GraySpace**, "A simulated internet for the exercise range".

## Intro Slides (2)

1. The internet around the exercise: ISPs with Border Gateway Protocol (BGP) and Open Shortest Path First (OSPF) routers, core DNS servers and
   certificate authorities, and enclaves attached at the edge of the core.
2. Concepts: **core** (the provider network, shipped as a version), **enclave** (sites, hosts
   and names at the edge), **deployment** (one core and its enclaves, running).

## Demo Scenes

All scenes sign in off camera as `builder` (GraySpace's local accounts).

1. **Building a deployment** (`build`, deployment `bwr`, empty): the build wizard.
   - Core: the shipped version, 134 routers and 15 ISPs; full scope (both tiers); the
     readiness checks pass.
   - Enclaves: the Brightwater enclave from the library: one site (`mill`) on Comcast in Ashburn
     with a Demilitarized Zone (DMZ) and an office Local Area Network (LAN); hosts with images and roles: web, mail, and a Virtual Private Network (VPN) portal
     (DMZ), a file server, four office desktops with the GHOSTS-client role; and the "news"
     internet host.
   - DNS: the core's top-level domains, hosting servers and resolvers, and the enclave's domains and records.
   - Certificates: each published name and the core CA that signs it.
   - Review, then deploy: the rollout's two steps (the core, then enclave `bw`) and their stages
     stream until it succeeds (a time-lapse beat).
2. **The map** (`map`, deployment `net1`, live with instance `bw`):
   - routers colored by ISP, links colored by kind (internal, peering, transit) and by state;
   - the ISP filter narrowed to Comcast, then back;
   - router `com-ash` by search: ISP, Autonomous System Number (ASN), location, loopback; live BGP sessions and OSPF
     neighbors; the Interfaces tab;
   - the Brightwater site (diamond) attached to it, and the news host (square).
3. **The enclave's hosts** (`instance`): the Enclaves page, instance `bw`: the site's public
   address and segments, host cards (address, segment, image, roles, public addresses in the
   DMZ), and the internet host.
4. **Core services** (`services`): the DNS page by role (root, Top-Level Domain (TLD), hosting, resolvers),
   narrated as a **delegation hierarchy** (each level delegates the names beneath it; resolvers
   follow the chain from the root down). GraySpace has no DNS replication, and the narration
   doesn't use the word. Then the Certificates page: the four CA cards.
5. **Failure and recovery** (`failure`): on camera, the builder shuts down `lum-ash`'s `eth2`
   (the peering link from Lumen to the `ntt-ash` router in Ashburn) from the router panel's Interfaces tab. The BGP session
   to `ntt-ash` shows `DOWN`; with the map filtered to those two providers, the link is red. Then the
   interface comes back up: the session is `UP`, and with every ISP shown the link is green again.

## Closing

- The Crucible outro; the narration points to GraySpace's and Crucible's documentation.

## Notes for Scripting

- **Never clicked** (they need a real Proxmox platform): router and host consoles, Desktop
  (noVNC), traffic shaping (the link panel), Create Domain and zone records, Issue Certificate
  and revoke, host Stop/Start. The narration describes what GraySpace does, not how this copy
  runs.
- **Resets:** `build` empties `bwr` (`reset_wizard`); `map` and `failure` discard `net1`'s core
  changes (`reset_core`), and `failure` does it again in `after:`.
- **The map's link colors** are redrawn when a link is drawn again (GraySpace 1.1.1 passes the
  color to react-leaflet's `Polyline` as a prop, which it applies only on creation), so the
  failure scene shows the red link through the ISP filter, which redraws the links.
- **The Core step's readiness panel** also lists a check of the GraySpace server's own
  configuration; the `build` scene leaves that one check out of the page (a Playwright route in
  `setup()`), and the panel shows the core version check and "Ready to deploy".
- **DNS names on host cards:** in this setup the instance's hosts list no DNS names, so the
  names are shown in the wizard's DNS and Certificates steps instead.
