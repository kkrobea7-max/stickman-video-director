# Finance Shorts pipeline (vidpipe)

A near-automatic loop that finds what is working in finance short video, has Claude Code script and render new videos with the stickman skill, and posts them to **YouTube Shorts, Instagram Reels and TikTok**. Free by default. The only human step is approving scripts.

```
ideas  ->  study (watch)  ->  hunt angles + script + raise the bar  ->  review digest  ->  YOU APPROVE  ->  voice (VoiceStudio)  ->  render (rotating looks)  ->  QA (watch + ffprobe)  ->  publish  ->  weekly report
```

`vidpipe` itself is stdlib-only Python 3.10+. It keeps the queue, finds ideas, checks finance compliance, posts and reports. Claude Code does the creative steps by following [`routines/produce.md`](routines/produce.md).

## What it costs

| Piece | Free route | Notes |
| --- | --- | --- |
| Trend research | YouTube Data API key | ~6 search calls a day of the 100 free |
| Money topics people discuss | Reddit, Google Trends, RSS | Free, no key; on by default (`ideas.trends`) |
| Scripts, render, QA | Your Claude Code plan | Stickman B9 draws in code: no image or video API |
| Voice | VoiceStudio (local, open source, your cloned voice) | Runs on your computer, no key. Kokoro through the stickman skill if you'd rather not use VoiceStudio |
| Number checks | `vidpipe calc` | Built in |
| YouTube posting | YouTube Data API | 100 uploads a day free |
| Instagram posting | Instagram Graph API | 25 posts per 24 hours per account |
| TikTok posting | Buffer Free plan + API key | Buffer posts publicly; TikTok's own API is private-only until an app audit |

## Set up (about 30 minutes, once)

```bash
cd pipeline
cp config.example.json config.json   # edit keywords, caps, hashtags, disclaimer
python3 -m vidpipe doctor            # shows what is still missing
```

Secrets go in `~/.config/vidpipe/.env` (mode 600) or the environment, never in `config.json`:

```ini
YOUTUBE_API_KEY=...            # idea research + stats
YT_CLIENT_ID=...               # YouTube uploads (OAuth "Desktop app" client)
YT_CLIENT_SECRET=...
YT_REFRESH_TOKEN=...           # written for you by: python3 -m vidpipe auth youtube
IG_USER_ID=...                 # Instagram Professional account ID
IG_ACCESS_TOKEN=...            # long-lived token with instagram_content_publish
BUFFER_API_KEY=...             # Buffer > Settings > API
BUFFER_ORG_ID=...              # from: python3 -m vidpipe buffer-channels
BUFFER_TIKTOK_CHANNEL_ID=...
```

1. **YouTube:** in Google Cloud Console create a project, enable *YouTube Data API v3*, create an API key and an OAuth client of type *Desktop app*. On the OAuth consent screen, set the app to **In production** (unverified is fine for your own channel); apps left in *Testing* get refresh tokens that expire after 7 days. Then run `python3 -m vidpipe auth youtube` on your own computer.
2. **Instagram:** switch the account to Professional (Creator or Business) and link it to a Facebook Page. In Meta for Developers create an app with *Instagram API with Facebook Login for Business*, grant `instagram_basic` and `instagram_content_publish`, and generate a long-lived token. Long-lived tokens last about 60 days; refresh them before they expire.
3. **TikTok via Buffer:** on Buffer's Free plan, connect your TikTok account (YouTube and Instagram don't need to be in Buffer, because vidpipe posts to them directly). Create an API key, then run `python3 -m vidpipe buffer-channels` and copy the org and TikTok channel IDs.
4. **Skills:** install the stickman skill (this repo) and the watch skill (claude-video) in Claude Code. Optional: the be-ambitious skill (`git clone https://github.com/kkrobea7-max/be-ambitious ~/.claude/skills/be-ambitious`); the producer routine already follows it.
5. **Voice (VoiceStudio):** install [VoiceStudio](https://github.com/debpalash/VoiceStudio) (fork: kkrobea7-max/voicestudio) and let its first-run setup finish. Clone your voice from a clean recording of yourself into a voice profile, then run `python3 -m vidpipe voices` and put that profile's name in `config.json` under `voice.voicestudio.voice`. Leave the app open when Claude renders. VoiceStudio answers on `http://localhost:3900` with no key; only if it runs on another computer, set `voice.voicestudio.base_url` and `OMNIVOICE_API_KEY`.

## Daily use

| When | What | Who |
| --- | --- | --- |
| Morning | Run the [producer routine](routines/produce.md) in Claude Code | Claude |
| When it stops | Open `work/review/<date>.md` (from `vidpipe review`), then `python3 -m vidpipe approve <job>` (or tell Claude "approve it") | **You, ~10 min** |
| Same session | Claude renders, checks and marks jobs `checked` | Claude |
| 3 times a day | `python3 -m vidpipe publish --max 1` on a schedule (each platform's `daily_cap` is 3) | cron / scheduled task |
| Sunday | Run the [weekly review](routines/weekly-review.md) | Claude + 2 min of TikTok numbers from you |

Example crontab (times are your local time; finance content tends to do well around commutes and lunch, then let your own report decide):

```cron
30 7  * * *  cd ~/stickman-video-director/pipeline && python3 -m vidpipe publish --max 1 >> work/publish.log 2>&1
30 12 * * *  cd ~/stickman-video-director/pipeline && python3 -m vidpipe publish --max 1 >> work/publish.log 2>&1
0  19 * * *  cd ~/stickman-video-director/pipeline && python3 -m vidpipe publish --max 1 >> work/publish.log 2>&1
0  9  * * 0  cd ~/stickman-video-director/pipeline && python3 -m vidpipe report  >> work/report.log 2>&1
```

## Commands

| Command | Does |
| --- | --- |
| `ideas [--limit N] [--no-api]` | Ranks recent finance Shorts by view velocity and money topics trending on Reddit, Google Trends and RSS, queues new idea jobs, writes `work/ideas/<date>.md`. Falls back to `finance_seeds.json`. `--no-api` uses seeds only. |
| `status [--status S]` | Lists the queue |
| `meta <job> --title --caption --hook --hashtags [--publish-at]` | Sets post text; marks the job `scripted` once `script.md` exists; runs the compliance check |
| `check <job>` | Finance compliance check plus the retention lint |
| `review` | Writes the approval digest `work/review/<date>.md`: every scripted job with hook, title, caption, compliance result, retention score and narration, blocked jobs first, then best score first |
| `approve <job> [--force]` / `reject <job>` | The human gate. Compliance errors block approval unless `--force` |
| `voice <job> [--no-verify]` | Narrates an approved job with VoiceStudio: `narration.wav`, a read-back word check and `narration.words.json` word timings. Exit 4 when the take doesn't match the script, 3 when VoiceStudio isn't running |
| `voices` | Lists your VoiceStudio voice profiles |
| `calc grow\|loan\|payoff\|inflation\|double ... [--job J]` | Recomputes a worked money number; `--job` records it in the job's `math.md`, which the review digest shows |
| `attach <job> <mp4>` | Attaches the render, job becomes `rendered` |
| `template list` / `template pick <job> [--set ID]` | Lists the video looks, or picks one for a job: never one of the last two looks, and the one that best fits the story ([templates](templates/README.md)) |
| `qa <job> --pass/--fail --notes` | Records QA; `--pass` also checks 9:16, 5 to 180 s and audio with ffprobe, and runs the freshness gate |
| `fresh <job>` | Checks the render doesn't look like a copy of the last few videos (colour, layout, cut rhythm; fails at 0.5) |
| `publish [--dry-run] [--only youtube,instagram,tiktok] [--job J] [--max N]` | Posts `checked` jobs within each platform's `daily_cap`, at most N videos per run |
| `report [--days 7]` | Pulls YouTube and Instagram stats (TikTok from `work/tiktok_stats.csv`) and ranks videos |
| `auth youtube` / `buffer-channels` / `doctor` | Setup helpers |

## Video looks

Videos rotate between looks so the channel never feels like one template: the original whiteboard, a night time-lapse, a paper-statement investigation, kinetic type, and two stickman skill styles (B3 Retro TV, B10 Slice of life). `vidpipe template pick` chooses per job and `qa --pass` blocks a render that looks too much like a recent one. See [templates/README.md](templates/README.md).

## Calculator website (link in bio)

`site/` is a free calculator and unit-converter website for Cloudflare Pages. Point each platform's bio at the finance calculator your videos use most (for example `/finance/credit-card-payoff/`), or at the finance section. See [site/README.md](../site/README.md).

## Finance guardrails

`vidpipe check` blocks guaranteed-return claims, "risk-free" (except the risk-free rate), get-rich-quick lines, buy/sell calls on a stock, ticker or coin, and "100x" pumps. It warns on income claims, absolute claims, tax-avoidance tips and referral pitches. Every post gets the configured disclaimer. It is a safety net, not legal review.

## Narration (VoiceStudio)

`vidpipe voice <job>` sends the approved `## Narration` text to your local VoiceStudio (`POST /v1/audio/speech`, your cloned voice profile) and saves `narration.wav`. It then transcribes the take with VoiceStudio's own local Whisper and compares it with the script. Over 8% word error (`voice.verify.max_word_error`) usually means a number was read wrong or a line was dropped, so it stops before a bad take gets rendered. The word timings go to `narration.words.json` so captions land on the spoken words. The render uses this file as its voice track instead of making speech again. `attach` warns when the script changed after the take was made.

A cloned voice is synthetic media, so vidpipe ticks YouTube's "altered or synthetic content" box for those uploads (`voice.disclose_synthetic`, on by default). Instagram and TikTok have their own AI labels in their apps; vidpipe can't set them through their posting APIs.

## Raise the bar (be-ambitious)

The producer routine's step 3d applies the [be-ambitious](https://github.com/kkrobea7-max/be-ambitious) skill to every script. The goal beyond the goal is a viewer who trusts the channel, so each script gets three real checks: a fact-checker recomputes every worked number with `vidpipe calc` (an outside check, never the writer's own arithmetic), a skeptic looks for the way a viewer could lose money acting on it, and an editor cuts to the beat. The target is compliance clean, retention 85+ and every spoken number in `math.md`. The weekly review tests one `insights.md` rule against the numbers each week and drops the ones that don't hold.

## Retention lint

`meta`, `check` and `review` also score each script out of 100 for the things that hold a viewer. It never blocks approval. It reads the `## Narration` section of `script.md` and flags: a hook over 15 words, scroll-past openers ("Did you know", "Hey guys", "In this video"), no concrete number, a last line that doesn't echo the hook (so the video won't loop), no closing comment question, sentences over 25 words, and narration outside 70 to 120 words (about 30 to 45 seconds). Tune the limits under `script` in `config.json`.

## Trend sources

`ideas` reserves `ideas.trends.jobs_per_run` (default 2) of each day's new jobs for money topics people are talking about, so scripts can be timely:

- **Reddit** hot posts from `personalfinance`, `povertyfinance`, `financialindependence`, `Frugal` and `investing`, ranked by upvotes plus comments per hour (comment-heavy questions make good Shorts).
- **Google Trends** daily searches for your `region`, kept only when the trend or its news mentions a finance term.
- **RSS/Atom** feeds you list in `ideas.trends.rss.feeds`.

Headlines that would fail the finance compliance check are dropped. Each source fails soft: an outage shows in the report and the run carries on. The producer routine turns these into general lessons, never quotes posters, and checks every number against a primary source.

## Credits

The trend sources, retry, retention lint, angle hunt and safe-zone rules adapt ideas from [Verticals v3](https://github.com/rushindrasinha/youtube-shorts-pipeline) (MIT) and [reels-af](https://github.com/Agent-Field/reels-af) (Apache-2.0). Step 3d and the weekly belief test follow [be-ambitious](https://github.com/robonuggets/be-ambitious) (MIT), from Felix Rieseberg's article on ambition with models. Narration comes from [VoiceStudio](https://github.com/debpalash/VoiceStudio) (AGPL-3.0), used as a separate app over its local API. See [`third_party/NOTICE.md`](third_party/NOTICE.md).

## Tests

```bash
cd pipeline && python3 -m pytest -q
```
