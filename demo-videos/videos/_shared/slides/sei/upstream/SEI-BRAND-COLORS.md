# SEI Brand Color Palettes

All slide content — CSS, SVG diagrams, inline styles — must use colors from the official palettes below. **Never use arbitrary hex colors.** The CSS custom properties in `theme/sei.css` are the canonical source: use `var(--token-name)` in CSS, and the hex values in SVGs and Markdown (where custom properties don't reach).

Palette swatches as delivered by SEI Communications live in `docs/sei/` (`cmu-core-colors.png`, `tartan-palette.png`, `campus-palette.png`) along with the Office templates.

| Palette | Name | Hex | CSS Variable |
|---------|------|-----|-------------|
| **CMU Core** | Carnegie Red | `#C41230` | `--cmu-red` |
| | Carnegie Red Dark | `#941120` | `--cmu-red-dark` |
| | Black | `#000000` | `--cmu-black` |
| | Steel Gray | `#BCBEC0` | `--cmu-steel-gray` |
| | Iron Gray | `#6D6E71` | `--cmu-iron-gray` |
| **Tartan** | Scots Rose | `#EF3947` | `--tartan-scots-rose` |
| | Gold Thread | `#FDB516` | `--tartan-gold-thread` |
| | Green Thread | `#009747` | `--tartan-green-thread` |
| | Teal Thread | `#6D6E71` | `--tartan-teal-thread` |
| | Blue Thread | `#008F91` | `--tartan-blue-thread` |
| | Highlands Sky Blue | `#028BC0` | `--tartan-sky-blue` |
| **Campus** | Machinery Hall Tan | `#BCB49E` | `--campus-tan` |
| | Kitanning Brick Beige | `#E4DAC4` | `--campus-beige` |
| | Hornbostel Teal | `#1F4C48` | `--campus-teal` |
| | Palladian Green | `#70A094` | `--campus-green` |
| | Weaver Blue | `#182B4B` | `--campus-blue` |
| | Skibo Red | `#94121F` | `--campus-red` |
| **PPT Accents** | Green | `#378855` | `--ppt-green` |
| | Blue | `#033672` | `--ppt-blue` |
| | Teal | `#37898A` | `--ppt-teal` |
| | Orange | `#EE5C38` | `--ppt-orange` |
| | Link Blue | `#0A50E1` | `--ppt-link` |
| | Visited Link | `#6EB2E6` | `--ppt-link-visited` |
| **Semantic** | Gold | `#FDB516` | `--cmu-gold` |
| | Blue | `#033672` | `--cmu-blue` |
| | White | `#FFFFFF` | `--cmu-white` |
| | Title Background | `#EAEAEA` | `--cmu-title-bg` |
| | Light Gray | `#E0E0E0` | `--cmu-steel-gray-light` |

## Usage rules

- **Primary accent**: Carnegie Red (`--cmu-red`) for headings, borders, highlights
- **Secondary text**: Iron Gray (`--cmu-iron-gray`) for subtitles, captions, footer text
- **Diagram boxes/backgrounds**: PPT accents (`--ppt-blue`, `--ppt-green`, `--ppt-teal`, `--ppt-orange`) for categorical color coding; campus palette for softer fills
- **Data visualization**: Tartan palette (Scots Rose, Gold Thread, Green Thread, Sky Blue, Blue Thread) for chart series
- **Light backgrounds**: `--cmu-steel-gray-light` (`#E0E0E0`) or `--campus-beige` (`#E4DAC4`)
- **Dark backgrounds**: `--campus-blue` (`#182B4B`) or `--campus-teal` (`#1F4C48`)
