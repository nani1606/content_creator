from __future__ import annotations

import json
import random
import re
from math import ceil
from pathlib import Path
from typing import List

from moviepy import ColorClip, CompositeVideoClip, ImageClip
from moviepy import vfx

from ..media_sources import MediaFetcher
from ..models import BuildResult, PipelineConfig, ProductionPlan, SceneSpec


class VideoBuilderAgent:
    def __init__(self, config: PipelineConfig) -> None:
        self.config = config
        self.feedback: List[str] = []
        self.fetcher = MediaFetcher(config)

    def set_feedback(self, feedback: List[str]) -> None:
        self.feedback = feedback

    def build(self, script: str, output_dir: Path) -> BuildResult:
        plan = self._plan(script)
        video_path = output_dir / "short_draft.mp4"
        self._render(plan, video_path)
        return BuildResult(plan=plan, video_path=video_path)

    def _plan(self, script: str) -> ProductionPlan:
        blocks = [b.strip() for b in re.split(r"\n\s*\n", script) if b.strip()]
        scene_interval = max(1, self.config.scene_interval_seconds)
        scene_count = max(1, ceil(self.config.target_duration_seconds / scene_interval))
        movie_title = self._extract_movie_title(script)

        scenes: List[SceneSpec] = []
        for idx in range(scene_count):
            text = blocks[idx % len(blocks)]
            start_sec = idx * scene_interval
            end_sec = min((idx + 1) * scene_interval, self.config.target_duration_seconds)
            query = self._extract_query(text, movie_title, idx + 1)
            scenes.append(
                SceneSpec(
                    start_sec=round(start_sec, 2),
                    end_sec=round(end_sec, 2),
                    text=text,
                    query=query,
                    camera_direction=random.choice(
                        ["zoom-in", "zoom-out", "pan-up", "pan-down", "pan-right", "pan-left"]
                    ),
                    animation=random.choice(["ken-burns", "slow-zoom", "drift"]),
                    transition=random.choice(["crossfade", "fade", "slide-left", "slide-right", "slide-up"]),
                )
            )

        return ProductionPlan(total_duration=self.config.target_duration_seconds, scenes=scenes)

    def _extract_movie_title(self, script: str) -> str:
        first_lines = script.splitlines()[:4]
        header = " ".join(first_lines)
        match = re.search(r"VIDEO\s*\d+\s*[-–]\s*([^\(\n]+)", header, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip()
        return ""

    def _extract_query(self, text: str, movie_title: str, scene_index: int) -> str:
        cleaned = re.sub(r"[^a-zA-Z0-9\s]", " ", text)
        tokens = [t for t in cleaned.split() if len(t) > 3][:5]
        if movie_title:
            context = " ".join(tokens[:2]) if tokens else "cinema still"
            return f"{movie_title} movie poster {scene_index} {context}".strip()
        if not tokens:
            return "cinema inspiration background"
        return " ".join(tokens)

    def _render(self, plan: ProductionPlan, output_file: Path) -> None:
        timeline_clips = []
        asset_manifest: List[dict] = []
        output_file.parent.mkdir(parents=True, exist_ok=True)
        transition = max(0.0, min(self.config.transition_seconds, 1.0))

        for i, scene in enumerate(plan.scenes):
            slot_duration = max(1.0, scene.end_sec - scene.start_sec)
            scene_duration = slot_duration + (transition if i > 0 else 0)

            media_path = self.fetcher.fetch_best_image(
                scene.query, output_file.parent / "assets", i, enforce_unique=True
            )
            meta = dict(self.fetcher.last_fetch_meta)
            meta["path"] = str(media_path) if media_path else ""
            meta["camera_direction"] = scene.camera_direction
            meta["animation"] = scene.animation
            meta["transition"] = scene.transition
            asset_manifest.append(meta)

            if media_path is not None and media_path.exists():
                bg = self._build_motion_background(
                    media_path=media_path,
                    duration=scene_duration,
                    camera_direction=scene.camera_direction,
                    animation=scene.animation,
                )
            else:
                bg = ColorClip(
                    size=(self.config.width, self.config.height),
                    color=(20, 20, 20),
                    duration=scene_duration,
                )

            clip = CompositeVideoClip([bg], size=(self.config.width, self.config.height))
            if i > 0 and transition > 0:
                clip = self._apply_transition_effect(clip, scene.transition, transition)

            start_time = scene.start_sec - (transition if i > 0 else 0.0)
            timeline_clips.append(clip.with_start(start_time))

        final = CompositeVideoClip(
            timeline_clips,
            size=(self.config.width, self.config.height),
        ).with_duration(self.config.target_duration_seconds)
        final.write_videofile(
            str(output_file),
            fps=self.config.fps,
            codec="libx264",
            audio=False,
            threads=4,
            preset="ultrafast",
            logger=None,
        )
        (output_file.parent / "asset_manifest.json").write_text(
            json.dumps(asset_manifest, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def _build_motion_background(
        self,
        media_path: Path,
        duration: float,
        camera_direction: str,
        animation: str,
    ) -> ImageClip:
        base = ImageClip(str(media_path)).with_duration(duration)
        cover_scale = max(self.config.width / base.w, self.config.height / base.h)
        working_scale = cover_scale * 1.22

        bg = base.resized(working_scale)
        overflow_x = max(0.0, bg.w - self.config.width)
        overflow_y = max(0.0, bg.h - self.config.height)

        bg = bg.with_position(self._pan_position(camera_direction, overflow_x, overflow_y, duration))

        if animation in {"ken-burns", "slow-zoom"}:
            if camera_direction == "zoom-out":
                bg = bg.with_effects([vfx.Resize(lambda t: 1.08 - 0.08 * min(1.0, t / duration))])
            else:
                bg = bg.with_effects([vfx.Resize(lambda t: 1.00 + 0.08 * min(1.0, t / duration))])

        return bg

    def _pan_position(self, camera_direction: str, overflow_x: float, overflow_y: float, duration: float):
        if duration <= 0:
            return ("center", "center")

        if camera_direction == "pan-right" and overflow_x > 0:
            return lambda t: (-overflow_x * (1.0 - min(1.0, t / duration)), -overflow_y / 2.0)
        if camera_direction == "pan-left" and overflow_x > 0:
            return lambda t: (-overflow_x * min(1.0, t / duration), -overflow_y / 2.0)
        if camera_direction == "pan-up" and overflow_y > 0:
            return lambda t: (-overflow_x / 2.0, -overflow_y * (1.0 - min(1.0, t / duration)))
        if camera_direction == "pan-down" and overflow_y > 0:
            return lambda t: (-overflow_x / 2.0, -overflow_y * min(1.0, t / duration))
        return ("center", "center")

    def _apply_transition_effect(self, clip: CompositeVideoClip, transition_name: str, duration: float):
        if transition_name == "fade":
            return clip.with_effects([vfx.FadeIn(duration)])
        if transition_name == "slide-left":
            return clip.with_effects([vfx.SlideIn(duration, "left")])
        if transition_name == "slide-right":
            return clip.with_effects([vfx.SlideIn(duration, "right")])
        if transition_name == "slide-up":
            return clip.with_effects([vfx.SlideIn(duration, "top")])
        return clip.with_effects([vfx.CrossFadeIn(duration)])
