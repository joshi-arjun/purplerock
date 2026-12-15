from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


# --- 1. LLM-Facing Draft Schemas (Strict, Gemini-compatible) ---

class BeatDraft(BaseModel):
    beat_id: str = Field(..., description="Unique ID like s1_sc1_b1")
    narration: str = Field(..., description="Exact spoken words for TTS.")
    visual_cue: str = Field(..., description="Detailed Manim visual action for this beat.")
    emphasis_phrase: Optional[str] = Field(
        None, description="Key phrase in narration to sync the visual climax with."
    )


class SceneDraft(BaseModel):
    scene_id: str = Field(..., description="Unique ID like s1_sc1")
    title: str
    visual_theme_notes: str
    beats: List[BeatDraft]


class SectionDraft(BaseModel):
    section_id: str = Field(..., description="Unique ID like s1")
    heading: str
    target_audience: Optional[str] = None
    scenes: List[SceneDraft]


class PlanDraft(BaseModel):
    video_title: str
    topic: str
    sections: List[SectionDraft]


# --- 2. Factory Execution Schemas (Enriched down the assembly line) ---

class Beat(BeatDraft):
    audio_path: Optional[str] = None
    audio_exact_sec: Optional[float] = None
    duration_sec: Optional[float] = None


class ScenePlan(BaseModel):
    scene_id: str
    title: str
    visual_theme_notes: str
    beats: List[Beat]
    manim_code_path: Optional[str] = None
    video_path: Optional[str] = None


class SectionPlan(BaseModel):
    section_id: str
    heading: str
    target_audience: Optional[str] = None
    scenes: List[ScenePlan]


class ProductionPlan(BaseModel):
    job_id: str
    format_name: str
    video_title: str
    topic: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    sections: List[SectionPlan]

    @classmethod
    def from_draft(
        cls,
        draft: PlanDraft,
        job_id: str,
        format_name: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ProductionPlan:
        sections = []
        for sec in draft.sections:
            scenes = []
            for sc in sec.scenes:
                beats = [Beat(**b.model_dump()) for b in sc.beats]
                scenes.append(
                    ScenePlan(
                        scene_id=sc.scene_id,
                        title=sc.title,
                        visual_theme_notes=sc.visual_theme_notes,
                        beats=beats,
                    )
                )
            sections.append(
                SectionPlan(
                    section_id=sec.section_id,
                    heading=sec.heading,
                    target_audience=sec.target_audience,
                    scenes=scenes,
                )
            )
        return cls(
            job_id=job_id,
            format_name=format_name,
            video_title=draft.video_title,
            topic=draft.topic,
            metadata=metadata or {},
            sections=sections,
        )

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.model_dump_json(indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> ProductionPlan:
        return cls.model_validate_json(path.read_text(encoding="utf-8"))