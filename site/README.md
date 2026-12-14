# Honest Calc: calculator and unit-converter website

A free, fast calculator website: 33 calculators (finance, math, health, date and
time, everyday), a basic and scientific keypad calculator, converters for 11 kinds
of units and 49 popular conversion pages with ready-made tables. Every page shows
its formula, works on a phone, keeps nothing on a server and loads as one small file.

The finance calculators are also the bio link for the videos: point each bio at the
page your videos use most, for example `/finance/credit-card-payoff/` or `/finance/`.

## Files

- `catalog.py`: every calculator (page address, fields, explanation, formula, FAQ)
  and the list of popular conversions. Add a calculator here and its maths in
  `src/calcs.js` (`RUN[...]`); the build refuses an entry without maths.
- `units.json`: unit definitions (exact international factors).
- `src/`: styles, calculator maths, keypad expression parser and page behaviour.
- `build.py`: builds `dist/` (Python standard library only). Fails if a page passes
  100 KB or a calculator has no maths.
- `vectors.json` and `test_site.py`: known answers (a $320,000 mortgage at 6.5% is
  $2,022.62 a month, 100 °C is 212 °F, 1 acre is 43,560 sq ft...). Both the site's
  JavaScript and the video pipeline's maths are tested against them, and every
  internal link is checked. Run `python3 -m pytest -q site` from the repo root.
- `site.json`: site name, live address, newsletter link, analytics token.

## Put it online with Cloudflare Pages (free, about 10 minutes)

1. Sign up at dash.cloudflare.com (free plan).
2. Workers & Pages, Create, Pages, Connect to Git, pick this repository.
3. Build settings: framework preset **None**, build command `python3 site/build.py`,
   build output directory `site/dist`, production branch `main`.
4. The project name becomes the address, `https://<name>.pages.dev`.
5. Put that address in `site.json` (`base_url`). The next build adds a sitemap and
   canonical links, which search engines need.
6. Optional, free: Cloudflare Web Analytics token in `site.json`
   (`cloudflare_analytics_token`) counts visits without cookies.
7. Add the site in Google Search Console and submit `/sitemap.xml`.

Free plan limits: 500 builds a month and 20,000 files per site. Each push to `main`
rebuilds the site in a minute or two.

## Preview locally

```bash
python3 site/build.py && cd site/dist && python3 -m http.server
```

Then open http://localhost:8000.
