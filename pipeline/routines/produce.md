# Daily producer routine (for Claude Code)

Paste this into Claude Code from the repository root, or save it as a scheduled task.
It needs two skills installed: **directing-stickman-videos** (this repo) and **watch** (claude-video).
Run every command from the `pipeline/` folder.

---

You are producing short vertical finance videos for YouTube Shorts, Instagram Reels and TikTok.
The queue lives in `pipeline/work/queue/`; `python3 -m vidpipe status` shows it. Work through these steps in order and stop where a step says stop.

## 1. Top up ideas

If fewer than 3 jobs are in `idea` or `scripted`, run `python3 -m vidpipe ideas`. Read the new report in `work/ideas/`.

## 2. Study what worked (watch skill)

For each `idea` job that has `references` in its `job.json` (at most 3 jobs a run), use the **watch** skill on the top reference URL with the question:

> What happens in the first 2 seconds, how is the video structured beat by beat, how long is it, how are captions styled, and why would a viewer keep watching and comment?

Write the answer to `research.md` in that job's folder. Use what made it work; never copy its script, wording or visuals.

## 3. Write the script

Read `work/insights.md` first if it exists, and follow its rules. For each `idea` job (at most 3 a run), write `script.md` in its folder:

- 30 to 45 seconds of narration (about 80 to 115 words), one idea only.
- The hook is the first line and lands within 2 seconds. Use a pattern from `finance_seeds.json` `hook_patterns` or from `research.md`.
- Show one concrete worked number (for example, "$200 a month at 7% for 30 years is about $244,000"). Check the math.
- Plain words, short sentences, written for the stickman **B9 Whiteboard** style in 9:16: list the 4 to 7 scenes with what is drawn in each.
- End with a question that invites comments.
- Educational only: no guaranteed returns, no "buy/sell this stock or coin", no income claims, no tax-dodging tips.

Then set the metadata (this marks the job `scripted` and runs the compliance check):

```bash
python3 -m vidpipe meta <job> --title "<= 70 chars, curiosity, no clickbait lies" \
  --caption "<1-2 sentence caption>" --hook "<the first line>" --hashtags "#budgeting #moneytips"
```

Fix every compliance ERROR and rerun `meta` until it says clean or only shows warnings you can justify.

**Stop here** and list the scripted jobs with their hooks and titles for the owner to approve (`python3 -m vidpipe approve <job>`, or they can tell you "approve <job>"). Only approve on their word.

## 4. Render (stickman skill)

For each `approved` job, use the **directing-stickman-videos** skill, Code Engine style **B9**, native **9:16**, English, narration from `script.md`, the configured voice (Kokoro by default), captions, music and sound on. Keep the project folder outside the installed skill, for example `pipeline/work/renders/<job>/`.

- First video of a new series: follow the skill's 20-second preview step and get the owner's OK on the look.
- After that, reuse the approved style and voice; do not ask again for each video.

Attach the finished MP4:

```bash
python3 -m vidpipe attach <job> <path/to/final.mp4>
```

## 5. Check the render (watch skill)

Use the **watch** skill with `--engine local` on the job's `final.mp4` and check: the hook is visible and spoken in the first 2 seconds, captions are readable on a phone and inside the safe area, the narration matches `script.md`, the worked number is correct, and nothing breaks the rules in step 3. Then:

```bash
python3 -m vidpipe qa <job> --pass --notes "<what you checked>"   # also runs an ffprobe 9:16 / length / audio check
python3 -m vidpipe qa <job> --fail --notes "<what to fix>"        # sends it back for a re-render
```

## 6. Posting

Do not post from this routine. Posting is done by the scheduled `python3 -m vidpipe publish` job, which posts `checked` jobs within each platform's daily cap. Finish by printing `python3 -m vidpipe status`.
