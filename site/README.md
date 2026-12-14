# Calculator site (link in bio)

A free static site for the channel's bio link. Every video with maths gets its own
page at `/<code>/` with that video's numbers already filled in, and ends on
"Calculator in bio, code <code>." The landing page shows the latest 3 videos, a box
for the code, all calculators and every series.

- `build.py` builds `dist/` (Python standard library only). Each page carries its
  own CSS and JavaScript and the build fails if a page passes 100 KB, so pages open
  fast in the TikTok and Instagram in-app browsers.
- `videos/<code>.json` is one record per video, written by `vidpipe site add`.
- `src/calc.js` is the maths. It mirrors `pipeline/vidpipe/calc.py`, and both are
  tested against `vectors.json` (`pipeline/tests/test_site.py`), so the site can
  never show a different number from the video.
- `site.json` holds the name, the live address, the newsletter link and the
  analytics token.

## One-time setup on Cloudflare Pages (free, about 10 minutes)

1. Sign up at dash.cloudflare.com (free plan).
2. Workers & Pages, Create, Pages, Connect to Git. Pick this repository.
3. Build settings: framework preset **None**, build command `python3 site/build.py`,
   build output directory `site/dist`, production branch `main`.
4. Choose the project name. It becomes your address, `https://<name>.pages.dev`.
5. Put that address in `site/site.json` (`base_url`) and in `pipeline/config.json`
   (`site.base_url`). From then on `vidpipe publish` checks each video's page is
   live before posting it.
6. Optional, free: Cloudflare Web Analytics, add a site, copy its token into
   `site.json` (`cloudflare_analytics_token`). It counts visits without cookies, so
   there's no cookie banner.
7. Put `https://<name>.pages.dev` in your TikTok, Instagram and YouTube bios.

Free plan limits: 500 builds a month and 20,000 files per site. At 3 videos a day
that's about 90 builds a month, and about 18 years of video pages.

## Every day

`vidpipe site add` (in the producer routine) writes the page record; after QA,
`vidpipe site push` commits and pushes it, and Cloudflare rebuilds within a minute or
two. `vidpipe site build` builds locally to preview: `cd site/dist && python3 -m
http.server`, then open http://localhost:8000.

## Adding a newsletter

Create the newsletter (beehiiv's free plan works), then put its signup link in
`site.json` (`newsletter_url`). Every page shows it on the next build.
