# My Money Maths

Free money calculators with the maths shown: 13 calculators in four groups (pay off
debt, save and invest, home and loans, income and budget). Each has sliders, a live
chart, a year-by-year table with CSV download, and a Share button whose link reopens
with the visitor's numbers. Nothing anyone types is sent to a server: the numbers are kept
after the `#` in the address, the part browsers never send.

The calculators are also the bio link for the videos: point each bio at the page your
videos use most, for example `/credit-card-payoff/` or `/debt-payoff-planner/`.
Addresses from the first version (`/finance/...`) redirect to the new ones.

## Files

- `catalog.py`: every calculator (address, fields and their ranges, explanation,
  formula, FAQ). Its maths is `MM.RUN[run]` in `src/calcs.js`.
- `src/calcs.js`: the maths, pure functions with no page access (also runs in node).
- `src/app.js`: page behaviour. Builds every result with DOM calls and `textContent`;
  parses every input and link value into a bounded number before any maths runs, and says so
  under the box when it had to change one. Accepts `$1,234.50`, `5k`, `1.2m` and `6,5`.
- `src/style.css`: styles, in Hallmark's Almanac theme: slate paper, a pale printed
  sheet for results, figures in IBM Plex Mono, two rule weights and one deep magenta.
  Light and dark follow the device. Every colour and font is a token in `:root`; the
  first lines are Hallmark's stamp and any waivers, which the linter reads.
- `fonts/`: Hanken Grotesk, Newsreader and IBM Plex Mono, latin subsets, self-hosted so
  the CSP can stay at `font-src 'self'` (licences in `fonts/LICENSE.txt`).
- `design_check.py`: runs the two outside design linters on the built site, Hallmark's
  sloplint (github.com/kkrobea7-max/hallmark) at eight widths and Impeccable's detector
  (github.com/kkrobea7-max/impeccable) at four. `test_design_linters` runs it when both
  are installed and skips otherwise; `test_design_floor` holds the basics on every run.
- `defaults.json`: each calculator's answer to the numbers it opens with, so the answer is in
  the page for search engines, slow phones and visitors without JavaScript. `defaults.js`
  writes it; run the command at the top of that file after changing the maths or a default.
- `og.png`: the picture shown beside shared links. `og.html` is its source.
- `build.py`: builds `dist/` with the Python standard library. JS and CSS ship as
  content-hashed files under `/assets/` (cached for a year), and `_headers` sets a
  strict Content-Security-Policy (no inline code, no third parties, Trusted Types), HSTS,
  Permissions-Policy and frame blocking. The build fails on a bad catalog entry or a
  page over 60 KB.
- `oracle.py`: every calculator written a second time, separately, in 40-digit decimals. The
  tests give both versions the same 150 random inputs per calculator, across everything each
  field accepts, and compare the answers to the cent. Keep it independent of `calcs.js`.
- `vectors.json` and `test_site.py`: known answers (a $320,000 mortgage at 6.5% is
  $2,022.62 a month; $30,000 at 7% for 5 years is $594.04), the video pipeline's maths
  agreeing with the site's, debt-planner properties (avalanche never costs more
  interest than snowball across 300 random debt lists), every internal link alive, no
  inline code in any page, and a real-browser test under the real CSP that feeds the
  pages hostile links (script tags, oversized numbers, HTML in debt names) and checks
  they stay inert. Run `python3 -m pytest -q site` from the repo root.
- `site.json`: site name, live address, newsletter link, analytics token.

## Put it online with Cloudflare Pages (free)

1. Sign up at dash.cloudflare.com (free plan).
2. Workers & Pages, Create, Pages, Connect to Git, pick this repository.
3. Build settings: framework preset **None**, build command `python3 site/build.py`,
   build output directory `site/dist`, production branch `main`.
4. The project name becomes the address, `https://<name>.pages.dev`.
5. Connect mymoneymaths.com (registered at WordPress.com):
   1. In Cloudflare, Add a domain, enter `mymoneymaths.com`, pick the Free plan.
      Cloudflare shows two nameservers (like `ada.ns.cloudflare.com`).
   2. In WordPress.com, Upgrades, Domains, mymoneymaths.com, Name servers: turn
      off WordPress.com name servers and enter Cloudflare's two. Changes take from
      a few minutes up to 24 hours; Cloudflare emails when the domain is active.
   3. In the Pages project, Custom domains, add `mymoneymaths.com` and then
      `www.mymoneymaths.com`. Cloudflare creates the DNS records and the HTTPS
      certificate itself.
   Any WordPress.com email forwarding stops when the nameservers move; set it up
   again with Cloudflare Email Routing (free) if you use it.
6. `site.json` has `base_url` set to `https://mymoneymaths.com`, so every build adds
   a sitemap and canonical links. Change it if the address changes.
7. Optional, free: a Cloudflare Web Analytics token in `site.json`
   (`cloudflare_analytics_token`) counts visits without cookies; the CSP allows it
   automatically when the token is set.
8. Add the site in Google Search Console and submit `/sitemap.xml`.

## Preview locally

```bash
python3 site/build.py && cd site/dist && python3 -m http.server
```

Then open http://localhost:8000. The local server doesn't send `_headers`; the
browser test in `test_site.py` applies the real CSP.
