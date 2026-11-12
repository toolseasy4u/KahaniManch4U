"""Kids Cartoon Studio (cloud, free).

  python app/main.py run            -> make + upload the next video if one is due (used by the daily GitHub Action)
  python app/main.py run --force    -> make + upload now
  python app/main.py preview s005   -> make one story's video without uploading
  python app/main.py check          -> show progress and which scripts are ready
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import imagegen  # noqa: E402
import scriptgen  # noqa: E402
import tts  # noqa: E402
import video  # noqa: E402
from common import (OUTPUT, SCRIPTS, get_logger, load_cast, load_config, load_state, load_stories,  # noqa: E402
                    save_state)

log = get_logger()


def make_video(story, cfg):
    cast = load_cast()
    folder = OUTPUT / story["id"]
    folder.mkdir(exist_ok=True)
    log.info(f"📖 {story['id']}: {story['title']}")
    script = scriptgen.get_script(story, cfg, cast, log)
    (folder / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info(f"  {len(script['scenes'])} scenes, {script['word_count']} शब्द")
    refs = imagegen.ensure_character_refs(story, cfg, cast, folder, log)
    clips, durs = [], []
    for i, scene in enumerate(script["scenes"], 1):
        log.info(f"  🎨 scene {i}/{len(script['scenes'])}")
        img, aud, clip = folder / f"scene{i:02d}.png", folder / f"scene{i:02d}.mp3", folder / f"scene{i:02d}.mp4"
        imagegen.scene_image(scene, img, story, cfg, cast, refs, log)
        tts.narrate(scene["narration"], aud, cfg, log)
        durs.append(video.scene_clip(i - 1, img, aud, clip))
        clips.append(clip)
    final = folder / "final.mp4"
    if not final.exists():
        log.info("  🎬 वीडियो जोड़ रहे हैं…")
        video.assemble(clips, final, cfg, log)
    video.write_srt(script["scenes"], durs, folder / "captions.srt")
    thumb = imagegen.thumbnail(script, story, folder, cfg, cast, refs, log)
    total = sum(durs)
    log.info(f"  ✅ वीडियो तैयार ({int(total // 60)}:{int(total % 60):02d} मिनट)")
    return folder, script, thumb


def run(force=False):
    cfg, state, stories = load_config(), load_state(), load_stories()
    if not cfg["mock_mode"] and not (cfg["cf_account_id"] and cfg["cf_api_token"]):
        log.info("❌ CF_ACCOUNT_ID / CF_API_TOKEN secrets नहीं मिले")
        return 1
    hours = (time.time() - state.get("last_success", 0)) / 3600
    if not force and hours < cfg["interval_hours"] - 3:
        log.info(f"अभी वीडियो का समय नहीं ({cfg['interval_hours'] - hours:.0f} घंटे बाकी)।")
        return 0
    story = next((s for s in stories if s["id"] not in state["done"]), None)
    if not story:
        log.info("🎉 सारी कहानियाँ पूरी! data/stories.json में नई जोड़ो।")
        return 0
    folder, script, thumb = make_video(story, cfg)
    record = {"title": script["yt_title"], "made": time.strftime("%Y-%m-%d")}
    if not cfg["mock_mode"]:
        from youtube import upload
        vid, privacy = upload(folder / "final.mp4", thumb, folder / "captions.srt", script, cfg, state, log)
        record.update({"video_id": vid, "privacy": privacy})
    state["done"][story["id"]] = record
    state["last_success"] = time.time()
    save_state(state)
    left = len(stories) - len(state["done"])
    ready = len([s for s in stories if s["id"] not in state["done"] and (SCRIPTS / f"{s['id']}.json").exists()])
    log.info(f"बाकी कहानियाँ: {left}  •  तैयार scripts: {ready}")
    return 0


def preview(story_id):
    cfg = load_config()
    story = next(s for s in load_stories() if s["id"] == story_id)
    make_video(story, cfg)
    return 0


def check():
    state, stories = load_state(), load_stories()
    pending = [s for s in stories if s["id"] not in state["done"]]
    ready = [s["id"] for s in pending if (SCRIPTS / f"{s['id']}.json").exists()]
    print(f"Done: {len(state['done'])}/{len(stories)}  Next: {pending[0]['id'] if pending else '-'}  "
          f"Scripts ready ahead: {len(ready)} {ready[:8]}")
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    cmd = a[0] if a else "run"
    if cmd == "run":
        sys.exit(run(force="--force" in a))
    if cmd == "preview":
        sys.exit(preview(a[1]))
    if cmd == "check":
        sys.exit(check())
    print(__doc__)
