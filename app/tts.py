"""Free Hindi narration with edge-tts (Microsoft Edge read-aloud voices)."""
import asyncio
from pathlib import Path

from common import retry, run_ffmpeg


def narrate(text, path, cfg, log):
    if Path(path).exists():
        return
    if cfg["mock_mode"]:
        secs = max(4.0, len(text) / 14.0)
        run_ffmpeg(["-f", "lavfi", "-i", f"sine=frequency=220:duration={secs:.2f}", "-af", "volume=0.05",
                    "-c:a", "libmp3lame", "-b:a", "128k", path])
        return
    import edge_tts

    async def speak():
        await edge_tts.Communicate(text, cfg["voice"], rate=cfg["voice_rate"]).save(str(path))

    retry(lambda: asyncio.run(speak()), log=log, what="voice")
    if Path(path).stat().st_size < 2000:
        Path(path).unlink()
        raise RuntimeError("voice file empty")
