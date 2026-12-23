# Logos: sources

The eleven logo files are the official marks from the Crucible documentation repo,
[cmu-sei/crucible](https://github.com/cmu-sei/crucible), folder `docs/assets/` (the source of
https://cmu-sei.github.io/crucible/), at commit `731f3f0c570b326bc93e7a145a1f6d56261ad6b4`
(2026-11-27). They are copied byte for byte, only renamed. No other source was needed: every
app in scope has a logo there.

**Licence:** the repo's `LICENSE`, "MIT (SEI)": MIT plus the SEI no-warranty and distribution
notice, with Carnegie Mellon University's copyright notice dated 2021. The licence covers the files, not
trademarks: the names and marks are Carnegie Mellon University's. Use them only to identify
the apps, unaltered (no recolouring, cropping or redrawing).

Raw URLs: `https://raw.githubusercontent.com/cmu-sei/crucible/731f3f0c570b326bc93e7a145a1f6d56261ad6b4/<path>`.

| File | Mark | Path in cmu-sei/crucible | Format | sha256 (first 16) |
|---|---|---|---|---|
| `crucible.svg` | Crucible: near-black drop, rainbow "C" (the docs site's logo and favicon) | `docs/assets/cruciblelogo.svg` | SVG 260×260 (vector, one embedded bitmap layer) | `614a977a409ca6b2` |
| `player.svg` | Player: blue drop, white play triangle | `docs/assets/player-logo.svg` | SVG 260×260, vector | `0a443bfc8d985735` |
| `caster.svg` | Caster: amber drop, white droplet | `docs/assets/caster-logo.svg` | SVG 260×260, vector | `2cd09ff55278ec4b` |
| `alloy.svg` | Alloy: teal drop, white plus | `docs/assets/alloy-logo.svg` | SVG 260×260, vector | `fa9b7f1d9d11c5de` |
| `steamfitter.svg` | Steamfitter: red drop, white check mark | `docs/assets/steamfitter-logo.svg` | SVG 260×260, vector | `913dce6512ec0918` |
| `cite.png` | CITE: red drop, white rising arrow | `docs/assets/cite-logo.png` | PNG 260×260 (no SVG in the folder) | `a1d6681942442659` |
| `gallery.png` | Gallery: green drop, four white tiles | `docs/assets/gallery-logo.png` | PNG 260×260 (no SVG in the folder) | `642e8eb8c05a92c1` |
| `blueprint.png` | Blueprint: blue drop, white protractor | `docs/assets/blueprint-logo.png` | PNG 260×260 (no SVG in the folder) | `35513c28d1cb3b2b` |
| `topomojo.svg` | TopoMojo: magenta drop, white network tree | `docs/assets/topomojo-logo.svg` | SVG wrapping a 233×232 PNG: soft above ~260 px | `9eb4a53a437fa9fa` |
| `gameboard.svg` | Gameboard: olive-gold drop, white medal | `docs/assets/gameboard-logo.svg` | SVG wrapping a ~289×272 PNG: soft above ~260 px | `3d07a6d06c455c97` |
| `ghosts.png` | GHOSTS: black ghost holding a small white ghost (not in the drop style) | `docs/assets/ghosts_new.png` | PNG 260×260, black on transparent | `b65172b1834ef685` |
| `crucible-large.svg` | Crucible, for the outro (shown at 640 px): an all-vector build of `crucible.svg`, made by `pipeline/bin/crucible-logo-large.py` (below) | derived from `docs/assets/cruciblelogo.svg` | SVG 260×260, all vector | (generated) |
| `crucible-favicon.svg` | Crucible, as a favicon (16-32 px): the official drop and ring with the C in flat colour steps, cropped to the drop; built once, the output is committed | derived from `docs/assets/cruciblelogo.svg` | SVG, viewBox 216×216 of the 260 grid, all vector | (generated) |
| `crucible-favicon-32.png`, `crucible-favicon-180.png` | The same, as the PNG favicon fallback and the apple-touch-icon | rendered from `crucible-favicon.svg` | PNG 32×32, 180×180 | (generated) |

The slides show the marks at 260 px or less, so the PNGs and the bitmap-backed SVGs stay sharp.
The one exception is the outro's large Crucible logo, below.

## `crucible-large.svg` (the outro's logo)

The official `cruciblelogo.svg` is vector except for its rainbow "C", a 103×122 PNG embedded
at 1:1 in the 260-unit viewBox. At the outro's 640 px that bitmap is scaled about 2.5× and is
visibly soft and stair-stepped, and the docs folder (and Player.Ui's assets) have no larger
version. `pipeline/bin/crucible-logo-large.py` builds an all-vector copy without redrawing
anything by hand:

- the drop and its highlight: the official vector paths, verbatim;
- the C's outline: the official file's own vector ring segments (it hides them under the drop),
  used as a clip path and moved up 5 units to where the bitmap C sits, with thin bridges inside the ring that close the hairline gaps between
  the segments;
- the C's colours: sampled from the official bitmap, one per degree around its centre (the
  bitmap shades by angle only: the same colour at every radius).

At 260 px it is indistinguishable from the official file; large, it stays sharp. Its only
visible difference is that the C's two ends keep the vector segments' slightly rounded corners,
which the bitmap's 1:1 pixels can't show. Regenerate it after changing `crucible.svg`; the tests
fail when it is stale (`crucible-logo-large.py --check`).
The title card picks the file by the `logo` variable (`logos/<logo>`); see
`videos/_shared/README.md`.

Also seen, not used: the app UIs (`cmu-sei/<App>.Ui`, `src/assets/svg-icons/`) carry the same
glyphs without the drop colour; GHOSTS's new web UI (`cmu-sei/GHOSTS`,
`src/Ghosts.Frontend/public/favicon.svg`) has a green-tile ghost; gameboard-ui's favicon is a
green-tile medal. The docs folder's marks were preferred.

## `crucible-favicon.svg` (the favicon)

At 16–32 px neither official file works well: `crucible.svg`'s C is a bitmap, and
`crucible-large.svg` is 25 KB (377 wedges) with a margin that shrinks the mark in a browser tab.
A small variant was built once (the outputs are committed): the
official drop path verbatim (without its faint highlight), the official ring geometry (radius
36–61 around the C's centre, the same opening) drawn as 27 arcs of 10° each in colours sampled
from `crucible-large.svg`, and a viewBox that drops only the transparent margin. Colours and
proportions are the official mark's; nothing is recoloured or thickened. The same build made the
32 px PNG fallback and the 180 px apple-touch-icon.
