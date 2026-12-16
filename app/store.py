"""Keep every finished video in the repo's GitHub release "videos" (free, no size quota) so weekly
compilations can be made later without new pictures. Uses the `gh` CLI with GH_TOKEN (set in the workflow).
"""
import os
import subprocess
from pathlib import Path

TAG = "videos"


def _gh(*args, check=True):
    return subprocess.run(["gh", *args], check=check, capture_output=True, text=True)


def available():
    return bool(os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")) and \
        subprocess.run(["which", "gh"], capture_output=True).returncode == 0


def _ensure_release():
    if _gh("release", "view", TAG, check=False).returncode != 0:
        _gh("release", "create", TAG, "--title", "Saved videos (for compilations)",
            "--notes", "Har kahani ka final video aur thumbnail. Weekly compilation inhi se banta hai. Delete mat karna.",
            "--latest=false", check=False)


def save(story_id, video, thumb, log):
    """Upload final.mp4 + thumbnail as final-<id>.mp4 / thumb-<id>.jpg. Returns True on success."""
    if not available():
        return False
    try:
        _ensure_release()
        files = []
        for src, name in ((video, f"final-{story_id}.mp4"), (thumb, f"thumb-{story_id}.jpg")):
            if src and Path(src).exists():
                dst = Path(src).with_name(name)
                if dst != Path(src):
                    dst.write_bytes(Path(src).read_bytes())
                files.append(str(dst))
        _gh("release", "upload", TAG, *files, "--clobber")
        log.info(f"  💾 वीडियो सेव (compilation के लिए): {story_id}")
        return True
    except subprocess.CalledProcessError as e:
        log.info(f"  वीडियो सेव नहीं हुआ: {(e.stderr or str(e))[:200]}")
        return False


def fetch(story_id, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    _gh("release", "download", TAG, "-p", f"final-{story_id}.mp4", "-p", f"thumb-{story_id}.jpg",
        "-D", str(folder), "--clobber")
    return folder / f"final-{story_id}.mp4", folder / f"thumb-{story_id}.jpg"


def backfill(state, log):
    """Older uploads made before saving started: copy their final.mp4/thumbnail from recent run artifacts
    (GitHub keeps those 7 days) into the release, and mark them stored."""
    import json
    import os
    import tempfile
    if not available():
        return 0
    todo = {sid for sid, r in state.get("done", {}).items() if r.get("video_id") and not r.get("stored")}
    if not todo:
        return 0
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    arts = json.loads(_gh("api", f"repos/{repo}/actions/artifacts?per_page=100").stdout).get("artifacts", [])
    arts = [a for a in arts if a["name"] == "video" and not a["expired"] and a["size_in_bytes"] > 100000]
    saved = 0
    for a in arts:  # newest first
        if not todo:
            break
        with tempfile.TemporaryDirectory() as d:
            r = _gh("run", "download", str(a["workflow_run"]["id"]), "-n", "video", "-D", d, check=False)
            if r.returncode != 0:
                continue
            for sid in sorted(todo):
                v = next(Path(d).rglob(f"{sid}/final.mp4"), None)
                if not v:
                    continue
                t = next(Path(d).rglob(f"{sid}/thumbnail.jpg"), None)
                if save(sid, v, t, log):
                    state["done"][sid]["stored"] = True
                    todo.discard(sid)
                    saved += 1
    if todo:
        log.info(f"  ये पुराने वीडियो सेव नहीं मिले (artifact 7 दिन बाद मिट जाते हैं): {', '.join(sorted(todo))}")
    return saved
