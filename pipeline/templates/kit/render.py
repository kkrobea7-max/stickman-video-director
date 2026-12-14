"""Render a template scene for a job: mix its narration with the scene's own music and SFX,
draw every frame, and encode a 1080x1920 MP4.

    python3 templates/kit/render.py SCENE.py JOB_DIR OUT.mp4      # full render
    python3 templates/kit/render.py SCENE.py JOB_DIR --stills 2,9,20   # contact sheet -> JOB_DIR/stills.png

JOB_DIR holds narration.wav and narration.words.json (from `vidpipe voice`).
A scene module defines frame(c, t), DUR, MUSIC, MUSIC_GAIN, MUSIC_META and sfx()."""
import importlib.util
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage import mix, render, stills  # noqa: E402


def load(scene, job):
    sys.path.insert(0, str(Path(scene).resolve().parent))
    sys.argv = [scene, job]
    spec = importlib.util.spec_from_file_location("scene", scene)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


if __name__ == "__main__":
    scene, job, out = sys.argv[1], sys.argv[2], sys.argv[3]
    extra = sys.argv[4] if len(sys.argv) > 4 else None
    v = load(scene, job)
    if out == "--stills":
        times = [float(x) for x in extra.split(",")]
        stills(v.frame, times, f"{job}/stills.png", scale=4)
        print("wrote", f"{job}/stills.png")
    else:
        wav = f"{job}/mix.wav"
        mix(f"{job}/narration.wav", v.MUSIC, v.MUSIC_GAIN, v.sfx(), v.DUR, wav, f"{job}/music-provenance.json", v.MUSIC_META)
        render(v.frame, v.DUR, out, wav)
        print("done", out)
