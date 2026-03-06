from __future__ import annotations

from statistics import mean

from ..models import PipelineConfig, ProductionPlan, ReviewResult


class VideoReviewerAgent:
    def __init__(self, config: PipelineConfig) -> None:
        self.config = config

    def review(self, plan: ProductionPlan) -> ReviewResult:
        feedback: list[str] = []

        if plan.total_duration != self.config.target_duration_seconds:
            feedback.append("Duration mismatch: keep exact 40 seconds.")

        scene_lengths = [round(s.end_sec - s.start_sec, 2) for s in plan.scenes]
        avg_len = mean(scene_lengths) if scene_lengths else 0
        expected_scene_count = max(
            1, int(self.config.target_duration_seconds / max(1, self.config.scene_interval_seconds))
        )

        if avg_len > (self.config.scene_interval_seconds + 0.5):
            feedback.append("Scenes feel too long; increase visual changes.")

        if len(plan.scenes) < expected_scene_count:
            feedback.append(
                f"Need at least {expected_scene_count} scenes for {self.config.scene_interval_seconds}s pacing."
            )

        text_density_issues = sum(1 for s in plan.scenes if len(s.text) > 220)
        if text_density_issues:
            feedback.append("Some scenes have too much on-screen text.")

        score = 9.0
        score -= len(feedback) * 1.1
        score = max(1.0, round(score, 2))

        return ReviewResult(score=score, approved=score >= 7.5, feedback=feedback)
