"""Assemble scene images + narration into a 1080p video with gentle camera moves, music and captions."""
import random
import re
from pathlib import Path

from common import MUSIC, media_duration, run_ffmpeg

FPS = 25
LEAD = 0.3   # silence before each scene's narration
TAIL = 0.7   # breathing room after it


def _motion(i, frames):
    step = 0.12 / frames
    moves = [
        (f"min(1+{step}*on,1.12)", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),               # slow zoom in
        (f"max(1.12-{step}*on,1.0)", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),             # slow zoom out
        ("1.12", f"(iw-iw/zoom)*on/{frames}", "ih/2-(ih/zoom/2)"),                         # pan left -> right
        ("1.12", f"(iw-iw/zoom)*(1-on/{frames})", "ih/2-(ih/zoom/2)"),                     # pan right -> left
    ]
    return moves[i % len(moves)]


def scene_clip(i, image, audio, out):
    if Path(out).exists():
        return media_duration(out)
    dur = LEAD + media_duration(audio) + TAIL
    frames = int(round(dur * FPS))
    z, x, y = _motion(i, frames)
    vf = (f"[0:v]scale=2880:1620,zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s=1920x1080:fps={FPS},"
          f"fade=t=in:st=0:d=0.35,fade=t=out:st={dur - 0.35:.2f}:d=0.35,format=yuv420p[v];"
          f"[1:a]adelay={int(LEAD * 1000)}|{int(LEAD * 1000)},apad,atrim=0:{dur:.2f},"
          f"aresample=44100,aformat=channel_layouts=stereo[a]")
    run_ffmpeg(["-i", image, "-i", audio, "-filter_complex", vf, "-map", "[v]", "-map", "[a]",
                "-frames:v", frames, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                "-c:a", "aac", "-b:a", "160k", out])
    return dur


def assemble(clips, out, cfg, log):
    folder = Path(out).parent
    listfile = folder / "clips.txt"
    listfile.write_text("".join(f"file '{Path(c).as_posix()}'\n" for c in clips), encoding="utf-8")
    joined = folder / "joined.mp4"
    run_ffmpeg(["-f", "concat", "-safe", "0", "-i", listfile, "-c", "copy", joined])
    tracks = sorted([p for p in MUSIC.iterdir() if p.suffix.lower() in (".mp3", ".m4a", ".wav", ".ogg")])
    if not tracks:
        joined.replace(out)
        log.info("  (music/ फ़ोल्डर खाली है, बिना background music के वीडियो बना)")
        return
    track = random.choice(tracks)
    total = media_duration(joined)
    fc = (f"[1:a]volume={cfg['music_volume']},afade=t=in:st=0:d=2,afade=t=out:st={max(total - 4, 0):.2f}:d=4[m];"
          f"[0:a][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]")
    run_ffmpeg(["-i", joined, "-stream_loop", "-1", "-i", track, "-filter_complex", fc,
                "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", out])
    joined.unlink(missing_ok=True)
    log.info(f"  background music: {track.name}")


def _ts(t):
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(scenes, durations, path):
    """Hindi captions: each scene's sentences spread over its narration time."""
    lines, n, t0 = [], 1, 0.0
    for scene, dur in zip(scenes, durations):
        speak = max(dur - LEAD - TAIL, 0.5)
        parts = [p.strip() for p in re.split(r"(?<=[।!?\.])\s+", scene["narration"]) if p.strip()]
        total = sum(len(p) for p in parts) or 1
        t = t0 + LEAD
        for p in parts:
            d = speak * len(p) / total
            lines.append(f"{n}\n{_ts(t)} --> {_ts(t + d)}\n{p}\n")
            n += 1
            t += d
        t0 += dur
    Path(path).write_text("\n".join(lines), encoding="utf-8")
