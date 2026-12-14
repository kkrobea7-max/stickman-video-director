# Daily producer routine (for Claude Code)

Paste this into Claude Code from the repository root, or save it as a scheduled task.
It needs two skills installed: **directing-stickman-videos** (this repo) and **watch** (claude-video), plus the **VoiceStudio** app open on the same computer for narration (see the README). The **be-ambitious** skill is optional; step 3d already follows it.
Run every command from the `pipeline/` folder.

---

You are producing short vertical finance videos for YouTube Shorts, Instagram Reels and TikTok.
The queue lives in `pipeline/work/queue/`; `python3 -m vidpipe status` shows it. Work through these steps in order and stop where a step says stop.

## 1. Top up ideas

If fewer than 3 jobs are in `idea` or `scripted`, run `python3 -m vidpipe ideas`. Read the new report in `work/ideas/`. Jobs come from three places, shown in `job.json` `source`:

- `youtube-trending`: a finance Short that is getting views right now.
- `reddit`, `google_trends`, `news`: a money question or story people are talking about right now (free trend sources, no key).
- `seed`: an evergreen topic from `finance_seeds.json`.

## 2. Study what worked (watch skill)

For each `idea` job whose first reference has `kind` `youtube` (at most 3 jobs a run), use the **watch** skill on that URL with the question:

> What happens in the first 2 seconds, how is the video structured beat by beat, how long is it, how are captions styled, and why would a viewer keep watching and comment?

Write the answer to `research.md` in that job's folder. Use what made it work; never copy its script, wording or visuals.

For `reddit`, `google_trends` and `news` jobs, read the linked thread or article only to understand the question people are asking. Turn it into a general lesson: never quote or name a poster, never retell one person's story, and never present a headline as fact. Check every number you use against a primary source (IRS, SEC Investor.gov, Federal Reserve, BLS, SSA, CFPB or the company's own filing) and list them under `## Sources` in `script.md`.

## 3. Write the script (hunt, pick, then write)

Read `work/insights.md` first if it exists, and follow its rules. For each `idea` job (at most 3 a run):

**a. Hunt four angles.** In `candidates.md` in the job folder, write one line for each angle in `finance_seeds.json` `angles` (named_source, myth_reversal, dated_event, everyday_stake): the core claim in 25 words or fewer, the worked number, and its source. Score each 1 to 10 on novelty (how few viewers know it), specificity (a named rule, year or number), hookability (would a thumb stop in 1 second) and narratability (works as 40 seconds of speech with stick figures). Drop any angle that needs a buy or sell call, a prediction or a guarantee.

**b. Draft the top two.** Write both as full narrations in the delayed-reveal shape below, then compare them head to head: hook strength first, then specificity, then loop-back, then plain spoken flow. Keep the winner in `script.md`; leave the runner-up in `candidates.md` so the owner can swap it in.

**c. The shape** (30 to 45 seconds, about 80 to 115 words, one idea only):

1. **Tease** (under 15 words, lands in 2 seconds). Pose the question; don't give the answer, name or year yet. Pick a shape from `finance_seeds.json` `open_styles` or `hook_patterns`, or from `research.md`. Never open with "Did you know", "Hey guys", "In this video" or "You won't believe".
2. **Common belief** (optional, one sentence). What most people assume.
3. **Reveal** (the body). The named rule, year or study, and one concrete worked number, for example "$200 a month at 7% for 30 years is about $244,000". Check the math.
4. **Payoff** (one sentence). Echo a distinctive word from the tease so the video loops back to its opening.
5. **Comment question.** End with a question viewers can answer.

Plain words, short sentences, written for a 9:16 video. The look is picked after approval (step 4b), so don't write for one style. Educational only: no guaranteed returns, no "buy/sell this stock or coin", no income claims, no tax-dodging tips.

Lay out `script.md` like this, so `vidpipe` can find the spoken words:

```markdown
## Narration
<the spoken words only>

## Scenes
1. <what is drawn while each part is spoken; 4 to 7 scenes>

## Sources
- <where each number comes from>
```

**d. Raise the bar (be-ambitious).** The goal beyond the goal is a viewer who trusts this channel enough to follow it, so one wrong number costs more than one weak hook. Run three real checks on the winner. Each one does the expert's job, not their voice:

1. **Fact-checker.** Open the primary source for every number. Recompute every worked number with the calculator, never your own arithmetic, and record it on the job:

   ```bash
   python3 -m vidpipe calc grow --monthly 200 --rate 7 --years 30 --job <job>
   python3 -m vidpipe calc loan --amount 300000 --rate 6.5 --years 30 --job <job>
   python3 -m vidpipe calc payoff --amount 5000 --rate 22 --payment 150 --job <job>
   python3 -m vidpipe calc inflation --amount 1000000 --rate 3 --years 30 --job <job>
   python3 -m vidpipe calc double --rate 8 --job <job>
   ```

   If the calculator disagrees with the script, the script changes. If no calculator kind fits, put the formula and the source table under `## Sources`.
2. **Skeptic** (what a short seller does before betting against a claim). Find the strongest way a viewer could act on this script and lose money: fees, taxes, inflation, a historical average sold as a promise, sequence of returns. If it changes the takeaway, add one plain clause ("before fees", "a long-run average, not a promise"). When a big future number could mislead, check it in today's dollars with `calc inflation`.
3. **Editor.** Read the narration aloud at speaking pace. Cut every word that doesn't move tease, reveal or payoff, until the retention lint shows no length or long-sentence notes.

Hard target: compliance clean, retention 85 or more, and every spoken number listed in `math.md` (the review digest shows them to the owner). Report the real score. A missed target with honest numbers is fine; a faked one is not.

Then set the metadata (this marks the job `scripted`, runs the compliance check and prints a retention lint score):

```bash
python3 -m vidpipe meta <job> --title "<= 70 chars, curiosity, no clickbait lies" \
  --caption "<1-2 sentence caption>" --hook "<the first line>" --hashtags "#budgeting #moneytips"
```

Fix every compliance ERROR and rerun `meta` until it says clean or only shows warnings you can justify. Fix retention notes where you can (slow hook, no number, no loop-back); a score under 70 usually means the other draft was better.

**Stop here.** Run `python3 -m vidpipe review` and give the owner the digest path (`work/review/<date>.md`) and, for each job, its hook, title and score. They approve with `python3 -m vidpipe approve <job>`, or tell you "approve <job>". Only approve on their word.

## 4. Voice, then render (VoiceStudio + stickman skill)

**a. Voice the approved script** with the owner's VoiceStudio voice (free, local):

```bash
python3 -m vidpipe voice <job>
```

It writes `narration.wav` (the exact approved words), reads the take back with VoiceStudio's local Whisper and writes `narration.words.json` (word timings).

- **Exit 0:** the take matches the script. Use it.
- **Exit 4:** the read-back found differences, printed as `script '...' -> heard '...'`. Usually a number read the wrong way. Spell that number the way it should be spoken in `script.md` (same words, for example "two hundred forty-four thousand dollars"), then rerun. If the difference is only the transcriber, note it in QA and use the take.
- **Exit 3:** VoiceStudio isn't running. If `voice.voicestudio.voice` names the owner's cloned voice, don't swap in another voice for this series: leave the job `approved` and tell the owner to open VoiceStudio. If no voice is set, or `voice.engine` is `skill`, let the stickman skill make the speech (Kokoro).

**b. Pick the look, then render.** Run `python3 -m vidpipe template pick <job>`. It picks one of the looks in `templates/catalog.json`, never one of the last two used and the one that best fits the story, and prints how to render it. Use that look; don't fall back to the same style every time.

- **Kit looks** (`whiteboard`, `night-tower`, `paper-investigation`, `kinetic-type`): copy the template's `example.py` to `work/renders/<job>/scene.py`, keep its palette, type, caption style, camera and sound, and rewrite the scenes for this script. Each scene finds its moment by phrase from `narration.words.json`, so visuals land on the spoken words. Check stills with `python3 templates/kit/render.py work/renders/<job>/scene.py work/queue/<job> --stills 2,10,25`, then render to `work/renders/<job>/final.mp4`. See `templates/README.md`.
- **Skill looks** (`b3-retro-tv`, `b10-slice-of-life`): use the **directing-stickman-videos** skill, Code Engine, the style in `job.json` `template.style`, native **9:16**, English, captions, music and sound on. When `narration.wav` exists, copy it into the render project as its voice track (`voice.path`) and do not generate speech again; it is the owner's authorized voice. Build the captions from `narration.words.json`. Keep the project folder outside the installed skill, for example `pipeline/work/renders/<job>/`.

- The first time a look is used, show the owner a 20-second preview or the stills and get an OK on it.
- After that, reuse approved looks and the voice; do not ask again for each video.

Keep every burned-in caption and on-screen label inside the 9:16 safe zone, because TikTok, Reels and Shorts cover the rest with their own buttons and captions: on a 1080 x 1920 frame, stay between x 60 and 940 and y 200 and 1440 (the bottom 480 px and the right 140 px are covered). Short word-burst captions (one to three words at a time, large, high contrast) read best on phones.

Attach the finished MP4:

```bash
python3 -m vidpipe attach <job> <path/to/final.mp4>
```

## 5. Check the render (watch skill)

Use the **watch** skill with `--engine local` on the job's `final.mp4` and check: the hook is visible and spoken in the first 2 seconds, the voice is the one in `job.json` `narration.voice`, captions are readable on a phone and inside the safe zone from step 4, the last line echoes the hook, the narration matches `script.md`, the worked number is correct, and nothing breaks the rules in step 3. If the freshness gate fails, the video looks too much like a recent one: run `template pick` again (it will choose another look) and re-render. Then:

```bash
python3 -m vidpipe qa <job> --pass --notes "<what you checked>"   # also runs an ffprobe 9:16 / length / audio check and the freshness gate
python3 -m vidpipe qa <job> --fail --notes "<what to fix>"        # sends it back for a re-render
```

## 6. Posting

Do not post from this routine. Posting is done by the scheduled `python3 -m vidpipe publish` job, which posts `checked` jobs within each platform's daily cap. Finish by printing `python3 -m vidpipe status`.
