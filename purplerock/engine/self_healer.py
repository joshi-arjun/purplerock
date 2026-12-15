import os
import subprocess
from pathlib import Path
from typing import List, Optional

from pydantic import BaseModel, Field

from purplerock.core.llm_router import LLMRouter
from purplerock.engine.manim_introspector import build_live_api_context


class VisualQAReport(BaseModel):
    passed: bool = Field(..., description="True if frames look clean, legible, and overlap-free.")
    issues: List[str] = Field(
        default_factory=list,
        description="Specific visual defects found (e.g., overlapping text, clipped edges, tiny font).",
    )
    fix_instructions: str = Field(
        default="",
        description="Concrete code changes needed to fix layout/overlaps while keeping exact beat timing.",
    )


QA_SYSTEM_PROMPT = """
You are a strict visual QA director for a 3Blue1Brown-style math channel.
Inspect these rendered video keyframes from a Manim scene and check for:
1. Overlapping text, equations, labels, or shapes.
2. Any text or math equation clipped or cut off near the edges of the frame.
3. Unreadable contrast or leftover clutter from previous animations.
4. Broken LaTeX (literal backslashes or garbled math).

Mark passed=true if the layout is clean and legible, even if minimalist.
Mark passed=false ONLY for real visual/layout defects, and give precise fix instructions.
"""

FIX_CODE_SYSTEM_PROMPT = """
You are an expert Manim Community Edition developer and debugger.
Fix the provided Python script so it compiles cleanly and passes visual QA.

CRITICAL RULES:
1. Output ONLY the full corrected Python file.
2. Use the LIVE INSTALLED MANIM API SIGNATURES provided in the prompt whenever fixing AttributeError or TypeError bugs.
3. Keep `from purplerock.engine.manim_kit import *` and its layout helpers (safe_fit, clear_stage, setup_scene).
4. NEVER alter the exact beat durations—the total run_time + wait time per beat MUST remain exact.
"""


def _probe_duration(video_path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(video_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    try:
        return max(1.0, float(res.stdout.strip()))
    except ValueError:
        return 5.0


def _extract_keyframes(
    video_path: Path,
    out_dir: Path,
    beat_durations: Optional[List[float]] = None,
) -> List[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    if beat_durations:
        timestamps = []
        cursor = 0.0
        for dur in beat_durations:
            timestamps.append(round(cursor + dur * 0.72, 2))
            cursor += dur
    else:
        dur = _probe_duration(video_path)
        timestamps = [round(dur * f, 2) for f in (0.15, 0.40, 0.65, 0.88)]

    paths: List[str] = []
    for idx, ts in enumerate(timestamps, start=1):
        png_path = out_dir / f"beat_{idx}.png"
        cmd = [
            "ffmpeg", "-y", "-loglevel", "error",
            "-ss", str(ts),
            "-i", str(video_path),
            "-frames:v", "1",
            "-q:v", "2",
            str(png_path),
        ]
        subprocess.run(cmd, check=False)
        if png_path.exists():
            paths.append(str(png_path))
    return paths
def _find_rendered_video(media_dir: Path, script_stem: str, class_name: str) -> Path:
    video_root = media_dir / "videos" / script_stem
    matches = [
        p for p in video_root.rglob(f"{class_name}.mp4")
        if "partial_movie_files" not in p.parts
    ]
    if not matches:
        raise FileNotFoundError(f"Could not find rendered {class_name}.mp4 under {video_root}")
    matches.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return matches[0]


def _run_manim(script_path: Path, class_name: str, quality_flag: str, media_dir: Path) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    project_root = str(Path.cwd().resolve())
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{project_root}{os.pathsep}{existing_pp}" if existing_pp else project_root

    cmd = [
        "manim",
        quality_flag,
        "--media_dir",
        str(media_dir),
        str(script_path),
        class_name,
    ]
    return subprocess.run(cmd, capture_output=True, text=True, env=env)


def render_with_self_healing(
    script_path: Path,
    class_name: str,
    scene_prompt: str,
    media_dir: Path,
    qa_dir: Path,
    llm: LLMRouter,
    draft_quality: str = "-ql",
    final_quality: str = "-qh",
    max_code_retries: int = 3,
    max_qa_retries: int = 2,
    enable_vision_qa: bool = True,
) -> Path:
    total_qa_attempts = (max_qa_retries + 1) if enable_vision_qa else 1
    rendered_draft: Optional[Path] = None

    for qa_attempt in range(1, total_qa_attempts + 1):
        compiled = False
        for code_attempt in range(1, max_code_retries + 2):
            print(f"    [SelfHealer] Rendering {class_name} ({draft_quality}, compile try {code_attempt})...")
            res = _run_manim(script_path, class_name, draft_quality, media_dir)
            if res.returncode == 0:
                compiled = True
                rendered_draft = _find_rendered_video(media_dir, script_path.stem, class_name)
                break

            err_tail = (res.stderr or res.stdout)[-2500:]
            if code_attempt > max_code_retries:
                raise RuntimeError(f"Manim failed after {max_code_retries} code retries for {class_name}:\n{err_tail}")

            print("    [SelfHealer] Compile failed. Introspecting Manim API & asking coder LLM to patch...")
            current_code = script_path.read_text(encoding="utf-8")
            api_context = build_live_api_context(current_code, err_tail)
            fix_prompt = (
                f"Scene Spec:\n{scene_prompt}\n\n"
                f"CURRENT CODE:\n{current_code}\n\n"
                f"ERROR TRACEBACK:\n{err_tail}\n\n"
                f"{api_context}\n\n"
                "Fix the error using the exact Manim signatures above and return the complete corrected Python script."
            )
            fixed_raw = llm.generate_text(FIX_CODE_SYSTEM_PROMPT, fix_prompt, tier="coder")
            script_path.write_text(llm.extract_python_code(fixed_raw), encoding="utf-8")

        if not compiled or not rendered_draft:
            raise RuntimeError(f"Failed to compile {class_name}")

        if not enable_vision_qa:
            break

        frames = _extract_keyframes(rendered_draft, qa_dir / class_name / f"qa_{qa_attempt}")
        if not frames:
            print("    [VisionQA] Could not extract frames; skipping visual check.")
            break

        print(f"    [VisionQA] Inspecting {len(frames)} keyframes (QA pass {qa_attempt}/{total_qa_attempts})...")
        qa_prompt = (
            f"Inspect these keyframes from Manim scene {class_name}.\n"
            f"Scene spec:\n{scene_prompt}\n"
            "Return VisualQAReport JSON."
        )
        report = llm.generate_json(QA_SYSTEM_PROMPT, qa_prompt, VisualQAReport, images=frames, tier="qa")

        if report.passed:
            print("    [VisionQA] PASSED.")
            break

        print(f"    [VisionQA] FAILED: {report.issues}")
        if qa_attempt >= total_qa_attempts:
            print("    [VisionQA] Max QA retries reached. Proceeding with best version.")
            break

        print("    [VisionQA] Patching layout based on visual critique...")
        current_code = script_path.read_text(encoding="utf-8")
        layout_fix_prompt = (
            f"Scene Spec:\n{scene_prompt}\n\n"
            f"CURRENT CODE:\n{current_code}\n\n"
            f"Visual QA Issues Found:\n{report.issues}\n"
            f"Fix Instructions:\n{report.fix_instructions}\n\n"
            "Adjust positioning, scaling (safe_fit), or clear_stage calls to fix these visual issues "
            "while keeping the exact beat timings."
        )
        fixed_raw = llm.generate_text(FIX_CODE_SYSTEM_PROMPT, layout_fix_prompt, images=frames, tier="coder")
        script_path.write_text(llm.extract_python_code(fixed_raw), encoding="utf-8")

    if final_quality != draft_quality:
        print(f"    [SelfHealer] Final crisp render for {class_name} ({final_quality})...")
        res = _run_manim(script_path, class_name, final_quality, media_dir)
        if res.returncode != 0:
            raise RuntimeError(f"Final {final_quality} render failed for {class_name}:\n{res.stderr[-2000:]}")
        return _find_rendered_video(media_dir, script_path.stem, class_name)

    assert rendered_draft is not None
    return rendered_draft