import asyncio
from pathlib import Path
from typing import Any, Dict

import edge_tts
from mutagen.mp3 import MP3

from purplerock.core.schemas import ProductionPlan


async def _synthesize_clip(text: str, voice: str, out_path: Path) -> None:
    communicate = edge_tts.Communicate(text=text, voice=voice)
    await communicate.save(str(out_path))


def run_tts(plan: ProductionPlan, job_dir: Path, config: Dict[str, Any]) -> ProductionPlan:
    audio_dir = job_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    voice = config["tts"]["voice"]
    padding = float(config["tts"]["beat_padding_sec"])

    for section in plan.sections:
        for scene in section.scenes:
            for beat in scene.beats:
                out_path = audio_dir / f"{beat.beat_id}.mp3"
                if not out_path.exists():
                    print(f"  [TTS] Generating {beat.beat_id}...")
                    asyncio.run(_synthesize_clip(beat.narration, voice, out_path))
                else:
                    print(f"  [TTS] Reusing cached {beat.beat_id}.mp3")

                exact_sec = MP3(str(out_path)).info.length
                beat.audio_path = str(out_path)
                beat.audio_exact_sec = round(exact_sec, 3)
                beat.duration_sec = round(exact_sec + padding, 3)

    plan.save(job_dir / "plan.json")
    return plan