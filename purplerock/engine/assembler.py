import subprocess
from pathlib import Path
from typing import Any, Dict, List

from purplerock.core.schemas import ProductionPlan


def _run_ffmpeg(args: List[str]) -> None:
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *args]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg failed ({' '.join(cmd)}):\n{res.stderr}")


def _write_concat_list(files: List[Path], list_path: Path) -> None:
    lines = [f"file '{f.resolve().as_posix()}'" for f in files]
    list_path.write_text("\n".join(lines), encoding="utf-8")


def run_assembler(
    plan: ProductionPlan, job_dir: Path, config: Dict[str, Any]
) -> Path:
    build_dir = job_dir / "build"
    build_dir.mkdir(parents=True, exist_ok=True)

    scene_clips: List[Path] = []

    for section in plan.sections:
        for scene in section.scenes:
            if not scene.video_path or not Path(scene.video_path).exists():
                raise FileNotFoundError(f"Missing video for scene {scene.scene_id}")

            padded_beats: List[Path] = []
            for beat in scene.beats:
                if not beat.audio_path or not beat.duration_sec:
                    raise ValueError(f"Missing TTS info for beat {beat.beat_id}")

                padded_path = build_dir / f"{beat.beat_id}_padded.mp3"
                # Pad trailing silence so audio beat matches exact Manim beat budget
                _run_ffmpeg([
                    "-i", beat.audio_path,
                    "-af", f"apad=whole_dur={beat.duration_sec}",
                    "-t", f"{beat.duration_sec}",
                    "-c:a", "libmp3lame",
                    "-b:a", "192k",
                    str(padded_path),
                ])
                padded_beats.append(padded_path)

            # Concatenate beat audios into one scene audio track
            audio_list = build_dir / f"{scene.scene_id}_audio.txt"
            _write_concat_list(padded_beats, audio_list)
            scene_audio = build_dir / f"{scene.scene_id}_audio.mp3"
            _run_ffmpeg([
                "-f", "concat", "-safe", "0",
                "-i", str(audio_list),
                "-c:a", "libmp3lame", "-b:a", "192k",
                str(scene_audio),
            ])

            # Mux scene video + scene audio
            muxed_scene = build_dir / f"{scene.scene_id}_muxed.mp4"
            _run_ffmpeg([
                "-i", scene.video_path,
                "-i", str(scene_audio),
                "-c:v", "copy",
                "-c:a", "aac",
                "-shortest",
                str(muxed_scene),
            ])
            scene_clips.append(muxed_scene)

    # Concatenate all muxed scenes
    video_list = build_dir / "scenes_concat.txt"
    _write_concat_list(scene_clips, video_list)
    narration_video = build_dir / "narration_only.mp4"
    _run_ffmpeg([
        "-f", "concat", "-safe", "0",
        "-i", str(video_list),
        "-c", "copy",
        str(narration_video),
    ])

    final_output = job_dir / "final.mp4"
    piano_path = Path(config["audio"]["piano_path"])
    piano_vol = float(config["audio"]["piano_volume"])

    if piano_path.exists():
        print("  [Assembler] Mixing soft piano track...")
        _run_ffmpeg([
            "-i", str(narration_video),
            "-stream_loop", "-1",
            "-i", str(piano_path),
            "-filter_complex",
            f"[1:a]volume={piano_vol}[bg];[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2[aout]",
            "-map", "0:v",
            "-map", "[aout]",
            "-c:v", "copy",
            "-c:a", "aac",
            str(final_output),
        ])
    else:
        print(f"  [Assembler] Warning: '{piano_path}' not found. Exporting without music.")
        final_output.write_bytes(narration_video.read_bytes())

    return final_output