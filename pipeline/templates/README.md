# Video looks (templates)

Every video gets one look from [`catalog.json`](catalog.json). `vidpipe template pick <job>` chooses it so a run of videos never feels like one template:

1. It never reuses a look from the last `templates.avoid_recent` jobs (default 2).
2. Of the rest, it takes the look whose `fits` words best match the job's topic, title and narration.
3. Ties go to the look used least recently.

`--set <id>` overrides the pick. `templates.include` / `templates.exclude` in `config.json` limit the rotation.

| id | Look | Best for | Renders with |
| --- | --- | --- | --- |
| `whiteboard` | One black pen draws and labels a diagram on near-white paper, red accent, handwriting | Comparisons, steps, budgets | kit, [`whiteboard/example.py`](whiteboard/example.py) |
| `night-tower` | Night sky to dawn, coins stack into a tower the camera rises with, gold = growth | Compounding, saving, retirement, "start early" | kit, [`night-tower/example.py`](night-tower/example.py) |
| `paper-investigation` | A paper document on a desk; camera pans across it, highlighter, pen, a rubber stamp | Credit cards, fees, loans, statements, fine print | kit, [`paper-investigation/example.py`](paper-investigation/example.py) |
| `kinetic-type` | Flat green/red/black colour fields, huge words, hard cuts, blocks that split | Rules of thumb, formulas, myths, quick numbers | kit, [`kinetic-type/example.py`](kinetic-type/example.py) |
| `b3-retro-tv` | Dark screens, glowing figures, scanlines | Money history, scams, curious facts | stickman skill, style B3 |
| `b10-slice-of-life` | White figures act out everyday choices at night or in a warm room | Spending habits, subscriptions, daily choices | stickman skill, style B10 |

## Rendering a kit look

Each kit look is a scene file written for one script. The example shows the look's rules (palette, type, caption style, camera, music, sound); keep those and rewrite the scenes for the new script.

```bash
mkdir -p work/renders/<job>
cp templates/<look>/example.py work/renders/<job>/scene.py      # then rewrite the scenes
python3 templates/kit/render.py work/renders/<job>/scene.py work/queue/<job> --stills 2,10,25   # contact sheet
python3 templates/kit/render.py work/renders/<job>/scene.py work/queue/<job> work/renders/<job>/final.mp4
```

The job folder needs `narration.wav` and `narration.words.json` from `vidpipe voice`. Scenes find their moments by phrase (`A("it grows")` is when those words start), so every animation lands on the spoken word. Example scripts are in [`examples/`](examples/).

Needs Python with `skia-python` and `numpy` (`pip install skia-python numpy`; on Linux also `libegl1`), `ffmpeg`, and this repo's stickman skill assets (fonts, music, sound effects). Music is Kevin MacLeod, CC BY 4.0: put the credit in each video's description.

## Freshness gate

`vidpipe qa <job> --pass` (and `vidpipe fresh <job>`) compares the new video with the last few rendered ones on colour, layout and cut rhythm, 0 to 1. At `templates.gate` (0.5) or above it fails: re-render in another look, or pass `--force`. Calibration: three videos in the one whiteboard template scored 0.66 to 0.75 against each other; the same three stories in different looks scored 0.19 to 0.34.

## Adding a look

Add a folder with an `example.py` scene, add it to `catalog.json` with honest `fits` words, render a sample, and run `vidpipe fresh` (or `vidpipe.freshness.check`) against the existing looks: a new look should score under 0.5 against every one of them.
