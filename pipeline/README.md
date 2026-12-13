# Finance Shorts pipeline (vidpipe)

A near-automatic loop that finds what is working in finance short video, has Claude Code script and render new videos with the stickman skill, and posts them to **YouTube Shorts, Instagram Reels and TikTok**. Free by default. The only human step is approving scripts.

```
ideas  ->  study (watch)  ->  script  ->  YOU APPROVE  ->  render (stickman B9)  ->  QA (watch + ffprobe)  ->  publish  ->  weekly report
```

`vidpipe` itself is stdlib-only Python 3.10+. It keeps the queue, finds ideas, checks finance compliance, posts and reports. Claude Code does the creative steps by following [`routines/produce.md`](routines/produce.md).

## What it costs

| Piece | Free route | Notes |
| --- | --- | --- |
| Trend research | YouTube Data API key | ~6 search calls a day of the 100 free |
| Scripts, render, QA | Your Claude Code plan | Stickman B9 draws in code: no image or video API |
| Voice | Kokoro (local, open source) | Or Gemini TTS free tier; ElevenLabs Starter is $6/mo |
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
4. **Skills:** install the stickman skill (this repo) and the watch skill (claude-video) in Claude Code.

## Daily use

| When | What | Who |
| --- | --- | --- |
| Morning | Run the [producer routine](routines/produce.md) in Claude Code | Claude |
| When it stops | Read the scripts, then `python3 -m vidpipe approve <job>` (or tell Claude "approve it") | **You, ~10 min** |
| Same session | Claude renders, checks and marks jobs `checked` | Claude |
| 2 to 3 times a day | `python3 -m vidpipe publish` on a schedule | cron / scheduled task |
| Sunday | Run the [weekly review](routines/weekly-review.md) | Claude + 2 min of TikTok numbers from you |

Example crontab (times are your local time; finance content tends to do well around commutes and lunch, then let your own report decide):

```cron
30 7  * * *  cd ~/stickman-video-director/pipeline && python3 -m vidpipe publish >> work/publish.log 2>&1
30 12 * * *  cd ~/stickman-video-director/pipeline && python3 -m vidpipe publish >> work/publish.log 2>&1
0  9  * * 0  cd ~/stickman-video-director/pipeline && python3 -m vidpipe report  >> work/report.log 2>&1
```

## Commands

| Command | Does |
| --- | --- |
| `ideas [--limit N] [--no-api]` | Ranks recent finance Shorts by view velocity, queues new idea jobs, writes `work/ideas/<date>.md`. Falls back to `finance_seeds.json`. |
| `status [--status S]` | Lists the queue |
| `meta <job> --title --caption --hook --hashtags [--publish-at]` | Sets post text; marks the job `scripted` once `script.md` exists; runs the compliance check |
| `check <job>` | Finance compliance check only |
| `approve <job> [--force]` / `reject <job>` | The human gate. Compliance errors block approval unless `--force` |
| `attach <job> <mp4>` | Attaches the render, job becomes `rendered` |
| `qa <job> --pass/--fail --notes` | Records QA; `--pass` also checks 9:16, 5 to 180 s and audio with ffprobe |
| `publish [--dry-run] [--only youtube,instagram,tiktok] [--job J]` | Posts `checked` jobs within each platform's `daily_cap` |
| `report [--days 7]` | Pulls YouTube and Instagram stats (TikTok from `work/tiktok_stats.csv`) and ranks videos |
| `auth youtube` / `buffer-channels` / `doctor` | Setup helpers |

## Finance guardrails

`vidpipe check` blocks guaranteed-return claims, "risk-free" (except the risk-free rate), get-rich-quick lines, buy/sell calls on a stock, ticker or coin, and "100x" pumps. It warns on income claims, absolute claims, tax-avoidance tips and referral pitches. Every post gets the configured disclaimer. It is a safety net, not legal review.

## Tests

```bash
cd pipeline && python3 -m pytest -q
```
