"""Shared paths, settings, logging and state. Secrets come from environment variables (GitHub Secrets)."""
import json
import logging
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SCRIPTS = ROOT / "scripts"      # ready-written episode scripts (written by Claude)
REFS = ROOT / "refs"            # character reference pictures, made once, committed to the repo
MUSIC = ROOT / "music"
OUTPUT = ROOT / "output"        # temporary work folder (not committed)
STATE_FILE = ROOT / "state.json"
SETTINGS_FILE = ROOT / "settings.json"

for p in (SCRIPTS, REFS, MUSIC, OUTPUT):
    p.mkdir(exist_ok=True)

DEFAULTS = {
    "channel_name": "Hariyali Van Ki Kahaniyan",
    "playlist_title": "हरियाली वन की कहानियाँ",
    "image_model": "@cf/black-forest-labs/flux-2-klein-4b",
    "fallback_image_model": "@cf/black-forest-labs/flux-1-schnell",
    "text_model": "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
    "voice": "hi-IN-SwaraNeural",
    "voice_rate": "-8%",
    "privacy_status": "public",
    "interval_hours": 48,
    "music_volume": 0.12,
    "scenes_min": 10,
    "scenes_max": 14,
}


def load_config():
    cfg = dict(DEFAULTS)
    if SETTINGS_FILE.exists():
        cfg.update(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
    env = os.environ
    cfg["cf_account_id"] = env.get("CF_ACCOUNT_ID", "")
    cfg["cf_api_token"] = env.get("CF_API_TOKEN", "")
    cfg["yt_client_id"] = env.get("YT_CLIENT_ID", "")
    cfg["yt_client_secret"] = env.get("YT_CLIENT_SECRET", "")
    cfg["yt_refresh_token"] = env.get("YT_REFRESH_TOKEN", "")
    cfg["mock_mode"] = env.get("KCS_MOCK") == "1"
    return cfg


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"done": {}, "last_success": 0, "playlist_id": ""}


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def load_cast():
    return json.loads((DATA / "cast.json").read_text(encoding="utf-8"))


def load_stories():
    return json.loads((DATA / "stories.json").read_text(encoding="utf-8"))


def get_logger():
    log = logging.getLogger("kcs")
    if not log.handlers:
        log.setLevel(logging.INFO)
        h = logging.StreamHandler(sys.stdout)
        h.setFormatter(logging.Formatter("%(asctime)s  %(message)s", "%H:%M:%S"))
        log.addHandler(h)
    return log


def ffmpeg_exe():
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("ffmpeg not installed")
    return exe


def run_ffmpeg(args):
    cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y"] + [str(a) for a in args]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError("ffmpeg failed: " + res.stderr[-1500:])


def media_duration(path):
    res = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", str(path)], capture_output=True, text=True)
    for line in res.stderr.splitlines():
        line = line.strip()
        if line.startswith("Duration:"):
            h, m, s = line.split(",")[0].split("Duration:")[1].strip().split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
    raise RuntimeError(f"Duration not found for {path}")


def retry(fn, tries=3, wait=10, log=None, what="call"):
    last = None
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            last = e
            if log:
                log.info(f"  {what} fail ({i + 1}/{tries}): {str(e)[:300]}")
            time.sleep(wait * (i + 1))
    raise last
