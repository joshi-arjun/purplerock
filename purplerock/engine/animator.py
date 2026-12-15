from pathlib import Path
from typing import Any, Dict

from purplerock.core.llm_router import LLMRouter
from purplerock.core.schemas import ProductionPlan, ScenePlan
from purplerock.engine.self_healer import render_with_self_healing


CODER_SYSTEM_PROMPT = """
You are an expert Manim Community Edition (manim>=0.18) developer creating
pristine 3Blue1Brown-style mathematical animations for Project Purplerock.

ALWAYS IMPORT AND USE OUR HOUSE LIBRARY AT THE TOP OF THE FILE:
    from manim import *
    from purplerock.engine.manim_kit import *

AVAILABLE HOUSE HELPERS IN manim_kit:
- Colors (pure #000000 black theme): PR_BG, PR_BLUE, PR_GOLD, PR_YELLOW, PR_TEAL, PR_CORAL, PR_PURPLE, PR_TEXT, PR_MUTED
- header = setup_scene(self, "Short Breadcrumb Title") -> sets #000000 background + pins top header
- safe_fit(mob, max_width=12.2, max_height=5.5) -> auto-scales so nothing clips off-screen
- place_in_stage(mob, zone="center"|"left"|"right"|"top"|"bottom") -> fits & clamps inside safe stage
- split_stage(left_mob, right_mob, buff=0.7) -> arranges diagram + equations cleanly side-by-side
- clear_stage(self, keep=[header], run_time=0.4) -> clears old objects between beats while keeping header
- play_title_card(self, title, subtitle="", duration=3.0) -> crisp section/level transition card
- play_tier_carousel(self, topic="...", levels=[...], duration=6.0) -> sliding spotlight tier intro carousel
- steps = build_derivation_steps([r"...", r"..."], font_size=38) + highlight_step(self, steps, idx, run_time=0.5)

3B1B MOTION PRINCIPLES:
1. Keep visual continuity across beats inside a scene: morph equations with
   TransformMatchingTex(...) or Transform(...), animate continuous changes with
   ValueTracker + always_redraw(...), and highlight with Indicate(...) rather than
   wiping the screen every beat.
2. Output ONLY valid Python code. No commentary outside the Python block.
3. Use ManimCE API ONLY (Create, MathTex(r"..."), Tex(r"..."), Axes, etc.)—NO external files/SVGs.
4. CRITICAL TIMING RULE:
   For every Beat, the sum of all run_time=... in self.play(...) PLUS all self.wait(...)
   (including clear_stage, play_title_card, or play_tier_carousel) MUST EQUAL that beat's
   exact duration_sec.
"""


def _build_scene_prompt(scene: ScenePlan) -> str:
    class_name = f"Scene_{scene.scene_id}"
    lines = [
        f"Class Name: {class_name}",
        f"Scene Title: {scene.title}",
        f"Theme Notes: {scene.visual_theme_notes}",
        "",
        "Beats to animate in exact order:",
    ]
    total_sec = 0.0
    for idx, beat in enumerate(scene.beats, start=1):
        dur = beat.duration_sec or 3.0
        total_sec += dur
        lines.append(
            f"- Beat {idx} ({beat.beat_id}) | EXACT DURATION = {dur:.2f}s\n"
            f"  Narration context: \"{beat.narration}\"\n"
            f"  Visual cue: {beat.visual_cue}"
        )
    lines.append(f"\nTotal Scene Duration MUST equal: {total_sec:.2f}s")
    lines.append(f"Write the complete Python file defining `class {class_name}(Scene):`.")
    return "\n".join(lines)


def run_animator(
    plan: ProductionPlan,
    job_dir: Path,
    llm: LLMRouter,
    config: Dict[str, Any],
    draft: bool = False,
) -> ProductionPlan:
    scenes_dir = job_dir / "scenes"
    media_dir = job_dir / "manim_media"
    qa_dir = job_dir / "qa_frames"
    scenes_dir.mkdir(parents=True, exist_ok=True)
    media_dir.mkdir(parents=True, exist_ok=True)

    m_cfg = config["manim"]
    draft_quality = m_cfg["draft_quality"]
    final_quality = draft_quality if draft else m_cfg["final_quality"]

    for section in plan.sections:
        for scene in section.scenes:
            class_name = f"Scene_{scene.scene_id}"
            script_path = scenes_dir / f"{scene.scene_id}.py"

            if scene.video_path and Path(scene.video_path).exists():
                print(f"  [Animator] Reusing rendered {class_name}.mp4")
                continue

            scene_prompt = _build_scene_prompt(scene)
            if not script_path.exists():
                print(f"  [Animator] Generating code for {class_name}...")
                raw_code = llm.generate_text(CODER_SYSTEM_PROMPT, scene_prompt, tier="coder")
                code = llm.extract_python_code(raw_code)
                script_path.write_text(code, encoding="utf-8")
            else:
                print(f"  [Animator] Reusing existing script {script_path.name}...")

            scene.manim_code_path = str(script_path)

            rendered_mp4 = render_with_self_healing(
                script_path=script_path,
                class_name=class_name,
                scene_prompt=scene_prompt,
                media_dir=media_dir,
                qa_dir=qa_dir,
                llm=llm,
                draft_quality=draft_quality,
                final_quality=final_quality,
                max_code_retries=int(m_cfg.get("max_code_retries", 3)),
                max_qa_retries=int(m_cfg.get("max_qa_retries", 2)),
                enable_vision_qa=bool(m_cfg.get("enable_vision_qa", True)),
            )
            scene.video_path = str(rendered_mp4)
            plan.save(job_dir / "plan.json")

    return plan