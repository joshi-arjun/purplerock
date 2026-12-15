from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from purplerock.core.format_base import VideoFormat
from purplerock.core.llm_router import LLMRouter
from purplerock.core.schemas import (
    BeatDraft,
    PlanDraft,
    ProductionPlan,
    SceneDraft,
    SectionDraft,
)


# --- Pass 1 Schema: Pure Pedagogy & Script (Zero Manim Talk) ---
class ScriptBeat(BaseModel):
    beat_id: str
    narration: str = Field(..., description="Warm, spoken-aloud sentences (18-30 words).")
    pedagogical_intent: str = Field(..., description="Why this beat exists conceptually.")
    emphasis_phrase: Optional[str] = None


class ScriptScene(BaseModel):
    scene_id: str
    title: str
    visual_metaphor_idea: str = Field(..., description="Core geometric/visual idea for this scene.")
    beats: List[ScriptBeat]


class ScriptSection(BaseModel):
    section_id: str
    heading: str
    target_audience: str
    scenes: List[ScriptScene]


class PedagogyScript(BaseModel):
    video_title: str
    topic: str
    shared_anchor_metaphor: str
    sections: List[ScriptSection]


PEDAGOGUE_SYSTEM = """
You are Grant Sanderson's head scriptwriter. Design a deeply intuitive, captivating
multi-level explanation—focusing 100% on story, curiosity, and natural spoken narration.

RULES:
1. SHARED ANCHOR METAPHOR: Anchor the topic in one vivid geometric/physical metaphor
   that evolves from Level 1 all the way to the highest level.
2. SECTION s0 (INTRO CAROUSEL): Always make the very first section `s0` with ONE scene
   `s0_sc1` and ONE beat `s0_sc1_b1` that opens with a curiosity hook on the topic and
   briefly previews the exact knowledge levels we are about to climb.
3. LEVEL SECTIONS (s1, s2, ...): Each level opens with a puzzle or question—NEVER
   "In this section we will learn...".
4. SPOKEN VOICE: Write for the ear, not a textbook. Use short punchy thoughts, rhetorical
   questions, and natural pauses. Strictly BAN AI clichés ("Let's dive in", "Crucial",
   "Tapestry", "Delve", "Buckle up", "In conclusion").
5. STRICT IDs:
   - Intro: section_id="s0", scene_id="s0_sc1", beat_id="s0_sc1_b1"
   - Tiers: section_id="s1","s2",..., scene_id="s1_sc1",..., beat_id="s1_sc1_b1",...
"""

DIRECTOR_SYSTEM = """
You are the Lead Visual Director for a 3Blue1Brown-style channel.
You receive a finished narration script (`PedagogyScript`) and must turn it into
a richly choreographed `PlanDraft` for Manim.

CRITICAL RULES:
1. NEVER change `narration`, `beat_id`, `scene_id`, or `section_id`—keep them IDENTICAL.
2. CAROUSEL INTRO (`s0_sc1_b1`): Its visual_cue MUST instruct:
   "Call play_tier_carousel(self, topic=..., levels=..., duration=beat_duration)."
3. LEVEL OPENINGS: On the first beat of every tier section (`s1_sc1_b1`, `s2_sc1_b1`, ...),
   instruct `play_title_card(...)` announcing that tier.
4. SHOW, DON'T TELL: Avoid walls of static text. Choreograph dynamic geometry:
   winding curves, moving dots, shaded areas, `ValueTracker` sweeps, `split_stage`
   (diagram on left, evolving equation on right), and `TransformMatchingTex`.
5. VISUAL CONTINUITY WITHIN A SCENE: In `visual_theme_notes` and each `visual_cue`,
   explicitly specify what stays on screen and transforms from Beat 1 -> Beat 2 -> Beat 3
   instead of wiping the screen after every beat.
"""


def _load_director_bible() -> str:
    bible_path = Path("config/director_bible.md")
    if bible_path.exists():
        return "\n\n=== 3B1B DIRECTOR'S BIBLE ===\n" + bible_path.read_text(encoding="utf-8")
    return ""


class NLevelExplainerFormat(VideoFormat):
    name = "n_level"

    def build_plan(
        self,
        topic: str,
        params: Dict[str, Any],
        llm: LLMRouter,
        job_id: str,
        draft: bool = False,
    ) -> ProductionPlan:
        levels: List[str] = params.get("levels") or [
            "no math background",
            "high school trig",
            "calculus",
        ]
        bible = _load_director_bible()

        if draft:
            scope = (
                "DRAFT MODE: Generate section s0 (1 intro beat previewing all requested levels) "
                "PLUS only 1 tier section (s1, using the first level) with 2 scenes and 2-3 beats per scene."
            )
            active_levels = levels[:1]
        else:
            scope = (
                f"FULL MODE: Generate section s0 (1 intro beat previewing all {len(levels)} levels) "
                f"PLUS {len(levels)} tier sections (s1..s{len(levels)}), one per level in exact order. "
                "Each tier section should have 3 to 4 scenes, with 4 to 5 beats per scene."
            )
            active_levels = levels

        # --- Pass 1: Pedagogue (Story & Script) ---
        print("  [Writer's Room 1/2] Pedagogue drafting hook, metaphor & narration...")
        ped_prompt = (
            f"Topic: {topic}\n"
            f"All Levels to Preview in s0 Carousel: {levels}\n"
            f"Tier Sections to Build: {active_levels}\n"
            f"Title style: '{topic} explained at {len(levels)} different levels'\n"
            f"{scope}\n"
            "Write the PedagogyScript JSON."
        )
        script = llm.generate_json(
            PEDAGOGUE_SYSTEM + bible,
            ped_prompt,
            PedagogyScript,
            tier="planner",
        )

        # --- Pass 2: Visual Director (Choreography) ---
        print("  [Writer's Room 2/2] Visual Director choreographing continuous Manim cues...")
        dir_prompt = (
            f"Topic: {topic}\n"
            f"Levels list for s0 carousel: {levels}\n"
            f"Locked PedagogyScript:\n{script.model_dump_json(indent=2)}\n\n"
            "Convert this into a visual PlanDraft JSON keeping all IDs and narrations verbatim."
        )
        plan_draft = llm.generate_json(
            DIRECTOR_SYSTEM + bible,
            dir_prompt,
            PlanDraft,
            tier="coder",
        )

        return ProductionPlan.from_draft(
            draft=plan_draft,
            job_id=job_id,
            format_name=self.name,
            metadata={
                "levels": levels,
                "draft": draft,
                "shared_anchor_metaphor": script.shared_anchor_metaphor,
            },
        )