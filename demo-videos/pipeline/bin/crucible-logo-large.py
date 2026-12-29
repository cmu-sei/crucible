#!/usr/bin/env python3
"""Build videos/_shared/slides/logos/crucible-large.svg, an all-vector Crucible logo for the
outro, from the official videos/_shared/slides/logos/crucible.svg.

Why: in the official file (cmu-sei/crucible docs/assets/cruciblelogo.svg) the drop is vector,
but the rainbow "C" on top of it is a 103x122 embedded PNG. Shown large (the outro's logo is
about 760 px), that bitmap is scaled 3x or more and looks soft and jagged.

How (nothing is redrawn by hand):
- the drop and its highlight are the official file's vector paths, copied verbatim;
- the C's outline is the union of the official file's own vector ring segments (the paths it
  hides under the drop), used as a clip path, moved up 5 units to where the bitmap C sits;
- the C's colours are sampled from the official bitmap, which shades by angle only (the same
  colour at every radius): one sample per degree around its centre (130, 130), drawn as
  thin overlapping wedges inside that clip.

The result matches the official mark at 260 px and stays sharp at any size.
Usage: crucible-logo-large.py [--check]   (--check: fail if the committed file is stale)
"""

from __future__ import annotations

import base64
import math
import re
import struct
import sys
import zlib
from pathlib import Path

LOGOS = Path(__file__).resolve().parents[2] / "videos" / "_shared" / "slides" / "logos"
SRC = LOGOS / "crucible.svg"
OUT = LOGOS / "crucible-large.svg"
CENTRE = (130.0, 135.0)  # centre of the official vector ring segments, in the 260x260 viewBox
#: The official bitmap C (translate(69 69), 103x122) is centred at (130, 130): 5 units above
#: the hidden vector ring. The vector C is moved up by this much to sit where the bitmap is.
BITMAP_SHIFT_Y = -5.0
SAMPLE_RADII = (42, 45, 48, 51, 54)  # inside the ring (inner ~35, outer ~61)
WEDGE_R = 75.0  # wedge length: past the ring's outer edge


def decode_png(data: bytes) -> tuple[int, int, int, list[bytearray]]:
    """(width, height, bytes per pixel, rows) of an 8-bit non-interlaced PNG."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    i, idat = 8, b""
    while i < len(data):
        n, kind = struct.unpack(">I4s", data[i:i + 8])
        chunk = data[i + 8:i + 8 + n]
        i += 12 + n
        if kind == b"IHDR":
            w, h, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", chunk)
        elif kind == b"IDAT":
            idat += chunk
    if depth != 8 or interlace:
        raise ValueError("only 8-bit, non-interlaced PNGs")
    bpp = {6: 4, 2: 3, 4: 2, 0: 1}[ctype]
    raw = zlib.decompress(idat)
    stride = w * bpp
    rows, prev, p = [], bytearray(stride), 0
    for _ in range(h):
        f, line = raw[p], bytearray(raw[p + 1:p + 1 + stride])
        p += 1 + stride
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            if f == 1:
                line[x] = (line[x] + a) & 255
            elif f == 2:
                line[x] = (line[x] + b) & 255
            elif f == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif f == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(line)
        prev = line
    return w, h, bpp, rows


def build(svg: str) -> str:
    img = re.search(r'<image width="(\d+)" height="(\d+)" transform="translate\((\d+) (\d+)\)" '
                    r'xlink:href="data:image/png;base64,([^"]+)"\s*/>', svg)
    if not img:
        raise ValueError("crucible.svg: the embedded C bitmap was not found")
    ox, oy = int(img.group(3)), int(img.group(4))
    w, h, bpp, rows = decode_png(base64.b64decode(img.group(5)))
    if bpp != 4:
        raise ValueError("crucible.svg: expected an RGBA bitmap")

    def colour(deg: int) -> tuple[int, int, int] | None:
        acc = []
        for r in SAMPLE_RADII:
            x = round(CENTRE[0] - ox + r * math.cos(math.radians(deg)))
            y = round(CENTRE[1] + BITMAP_SHIFT_Y - oy - r * math.sin(math.radians(deg)))
            if 0 <= x < w and 0 <= y < h:
                px = rows[y][x * 4:x * 4 + 4]
                if px[3] == 255:
                    acc.append(px[:3])
        if not acc:
            return None
        return tuple(round(sum(c[k] for c in acc) / len(acc)) for k in range(3))

    samples = {d: colour(d) for d in range(360)}
    opaque = [d for d, c in samples.items() if c]
    if len(opaque) < 200:
        raise ValueError(f"crucible.svg: the C bitmap gave only {len(opaque)} opaque samples")
    # The C's gap (to the right) has no samples: extend each end's colour into it, so the clip
    # path's ends get the bitmap's end colours.
    filled = dict(samples)
    for d in range(360):
        if filled[d] is None:
            up = next(samples[(d + k) % 360] for k in range(1, 360) if samples[(d + k) % 360])
            down = next(samples[(d - k) % 360] for k in range(1, 360) if samples[(d - k) % 360])
            k_up = next(k for k in range(1, 360) if samples[(d + k) % 360])
            k_down = next(k for k in range(1, 360) if samples[(d - k) % 360])
            filled[d] = up if k_up <= k_down else down

    segments = re.findall(r'<path class="cls-(?:[2-8]|10)" d="[^"]+"\s*/>', svg)
    drop = re.search(r'<path class="cls-9"[^>]*/>', svg)
    sheen = re.search(r'<path class="cls-1"[^>]*/>', svg)
    head = svg[:svg.index("<path ")]
    if len(segments) != 8 or not drop or not sheen:
        raise ValueError("crucible.svg: unexpected structure (ring segments, drop or highlight missing)")

    cx, cy = CENTRE
    wedges = []
    for d in range(360):
        r, g, b = filled[d]
        a0, a1 = math.radians(d - 0.5 - 0.35), math.radians(d + 0.5 + 0.35)  # overlap: no seams
        p0 = (cx + WEDGE_R * math.cos(a0), cy - WEDGE_R * math.sin(a0))
        p1 = (cx + WEDGE_R * math.cos(a1), cy - WEDGE_R * math.sin(a1))
        wedges.append(f'<path fill="#{r:02x}{g:02x}{b:02x}" d="M{cx:g},{cy:g}L{p0[0]:.2f},{p0[1]:.2f}L{p1[0]:.2f},{p1[1]:.2f}Z"/>')
    # The official segments meet with hairline gaps (invisible on a black drop at 260 px, a faint
    # line when large). A thin bridge across each boundary (every 30 degrees from 90 to 270),
    # kept inside the ring band (r 36.5-60.5: inner edge ~35.5, outer ~61), closes them without
    # changing the outline.
    bridges = []
    for d in range(90, 271, 30):
        pts = []
        for r, da in ((36.5, -0.6), (60.5, -0.6), (60.5, 0.6), (36.5, 0.6)):
            a = math.radians(d + da)
            pts.append(f"{cx + r * math.cos(a):.2f},{cy - r * math.sin(a):.2f}")
        bridges.append(f'<path d="M{"L".join(pts)}Z"/>')
    clip = "".join(s.replace(' class="cls-', ' data-seg="') for s in segments) + "".join(bridges)
    return (
        head.replace('<defs>', '<!-- Generated by pipeline/bin/crucible-logo-large.py from crucible.svg '
                     '(cmu-sei/crucible docs/assets/cruciblelogo.svg): the official vector drop, '
                     'and the C as the official ring outline filled with the official bitmap\'s '
                     'colours. Do not edit. --><defs>', 1)
        .replace('</defs>', f'<clipPath id="crucible-c">{clip}</clipPath></defs>', 1)
        + drop.group(0) + sheen.group(0)
        + f'<g transform="translate(0 {BITMAP_SHIFT_Y:g})"><g clip-path="url(#crucible-c)">{"".join(wedges)}</g></g></svg>\n'
    )


def main(argv: list[str]) -> int:
    out = build(SRC.read_text(encoding="utf-8"))
    if "--check" in argv:
        if not OUT.is_file() or OUT.read_text(encoding="utf-8") != out:
            print(f"{OUT} is stale: run pipeline/bin/crucible-logo-large.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(out, encoding="utf-8")
    print(f"wrote {OUT} ({len(out)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
