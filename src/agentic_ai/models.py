from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List


@dataclass
class PipelineConfig:
    pixabay_api_key: str
    pexels_api_key: str
    tmdb_api_key: str = ""
    max_agent_loops: int = 3
    target_duration_seconds: int = 40
    fps: int = 30
    width: int = 1080
    height: int = 1920
    scene_interval_seconds: int = 5
    transition_seconds: float = 0.35


@dataclass
class ScriptFeedback:
    score: float
    notes: List[str]


@dataclass
class CoachedScriptResult:
    initial_score: float
    final_score: float
    notes: List[str]
    final_script: str


@dataclass
class SceneSpec:
    start_sec: float
    end_sec: float
    text: str
    query: str
    camera_direction: str
    animation: str
    transition: str


@dataclass
class ProductionPlan:
    total_duration: int
    scenes: List[SceneSpec] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "total_duration": self.total_duration,
            "scenes": [
                {
                    "start_sec": s.start_sec,
                    "end_sec": s.end_sec,
                    "text": s.text,
                    "query": s.query,
                    "camera_direction": s.camera_direction,
                    "animation": s.animation,
                    "transition": s.transition,
                }
                for s in self.scenes
            ],
        }


@dataclass
class BuildResult:
    plan: ProductionPlan
    video_path: Path


@dataclass
class ReviewResult:
    score: float
    approved: bool
    feedback: List[str]

    def to_dict(self) -> dict:
        return {
            "score": self.score,
            "approved": self.approved,
            "feedback": self.feedback,
        }
