# SEI theme assets

What the slide templates (`../title.html`, `../intro.html`, `../closing.html`, `../theme.css`)
need from the SEI reveal.js theme (its palette, type, and layout), and nothing else.

| Path | What | License |
|---|---|---|
| `assets/*.png` | CMU/SEI unitmarks and the tartan wave, unmodified from the theme | CMU trademarks, see `assets/TRADEMARKS.md` |
| `fonts/OpenSans-latin-wght.woff2` | Open Sans, variable weight 300–800, Latin subset (`@fontsource-variable/open-sans` 5.3.0, `files/open-sans-latin-wght-normal.woff2`, npm integrity checked) | SIL Open Font License 1.1, `fonts/OpenSans-OFL.txt` |
| `upstream/sei.css` | the theme's stylesheet, unmodified: the source of the port. Not linked by any template (it imports Google Fonts) | as the theme |
| `upstream/SEI-BRAND-COLORS.md` | the theme's palette and color rules, unmodified | as the theme |

The theme loads Open Sans from Google Fonts; the slides use the vendored copy instead, so
rendering stays offline.
