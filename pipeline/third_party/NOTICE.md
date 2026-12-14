# Third-party notices

`vidpipe` adapts ideas, rules and short text from three open source projects and talks to one more over its API. No
code was copied verbatim; the pieces below were rewritten for this pipeline
(standard-library Python, finance-specific rules). Their licenses are kept here
as their terms require.

## Verticals v3 (youtube-shorts-pipeline)

- Source: https://github.com/rushindrasinha/youtube-shorts-pipeline (fork: kkrobea7-max/youtube-shorts-pipeline)
- Copyright (c) 2026 Rushindra Sinha
- License: MIT, full text in [`LICENSE-verticals-MIT.txt`](LICENSE-verticals-MIT.txt)

Used in:

| vidpipe file | What was adapted |
| --- | --- |
| `vidpipe/trends.py` | The idea of pulling topics from Reddit hot posts, RSS feeds and Google Trends, with a log-scaled popularity score |
| `vidpipe/http.py` | Exponential-backoff retry pattern (`retry.py`), limited here to GET requests |
| `vidpipe/scriptlint.py`, `finance_seeds.json` | Finance niche profile (`niches/finance.yaml`): hook templates, forbidden phrases, "lead with a number, no greeting" |

## reels-af (reels-finance)

- Source: https://github.com/Agent-Field/reels-af (fork: kkrobea7-max/reels-finance)
- Copyright 2025 AgentField Contributors
- License: Apache License 2.0, full text in [`LICENSE-reels-af-Apache-2.0.txt`](LICENSE-reels-af-Apache-2.0.txt)

Used in, with these changes:

| vidpipe file | What was adapted | Changes |
| --- | --- | --- |
| `vidpipe/scriptlint.py` | Delayed-reveal structure, loop-back rule and auto-fail openers from `agents/narrator.py`; judge priority order from `agents/judge.py` | Turned from LLM prompts into deterministic checks; adds finance rules (worked number, comment question) |
| `routines/produce.md`, `finance_seeds.json` | Four-hunter angle fan-out (`agents/hunters.py`), critic scoring dimensions (`agents/critic.py`), pairwise judge (`agents/judge.py`), open styles | Rewritten as steps Claude Code follows; angles re-cut for personal finance; sources required for every number |
| `routines/produce.md` | 9:16 safe-zone numbers from `planning/safe_zone.py` | Stated as render and QA rules instead of code constants |

reels-af ships no NOTICE file.

## be-ambitious

- Source: https://github.com/robonuggets/be-ambitious (fork: kkrobea7-max/be-ambitious), based on Felix Rieseberg's article "How to be more ambitious: a tutorial for humans with models"
- Copyright (c) 2026 RoboNuggets
- License: MIT, full text in [`LICENSE-be-ambitious-MIT.txt`](LICENSE-be-ambitious-MIT.txt)

| vidpipe file | What was adapted |
| --- | --- |
| `routines/produce.md` step 3d | Goal beyond the goal, the outside-judge rule, "do what the expert does" crew (fact-checker, skeptic, editor), a hard target reported honestly |
| `routines/weekly-review.md` step 4 | Challenge a belief from the raw data |
| `vidpipe/calc.py` | Exists as the outside judge for worked numbers (new code) |

## VoiceStudio

- Source: https://github.com/debpalash/VoiceStudio (fork: kkrobea7-max/voicestudio)
- License: AGPL-3.0

No VoiceStudio code is included. `vidpipe/voice.py` is new code that calls the VoiceStudio app's documented OpenAI-compatible HTTP API (`/v1/audio/speech`, `/v1/audio/transcriptions`, `/v1/audio/voices`) on the owner's own computer.

## JetBrains Mono (font, used by the `paper-investigation` look)

- Source: https://github.com/JetBrains/JetBrainsMono, Copyright 2020 JetBrains s.r.o.
- Files: `templates/kit/fonts/JetBrainsMono-Regular.ttf`, `JetBrainsMono-Bold.ttf`, from the Ubuntu `fonts-jetbrains-mono` package
- License: Apache-2.0, full text in [`templates/kit/fonts/LICENSE-JetBrainsMono.txt`](../templates/kit/fonts/LICENSE-JetBrainsMono.txt)

The other fonts, music and sound effects the looks use come from this repo's stickman skill assets, which carry their own licences (`skills/directing-stickman-videos/assets/fonts/` and `assets/b-audio-library/`).
