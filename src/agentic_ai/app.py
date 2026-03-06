from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv

from .agents.content_coach import ContentCoachAgent
from .agents.video_builder import VideoBuilderAgent
from .agents.video_reviewer import VideoReviewerAgent
from .models import PipelineConfig


def _load_config() -> PipelineConfig:
    load_dotenv()
    return PipelineConfig(
        pixabay_api_key=os.getenv("PIXABAY_API_KEY", "").strip(),
        pexels_api_key=os.getenv("PEXELS_API_KEY", "").strip(),
        tmdb_api_key=os.getenv("TMDB_API_KEY", "").strip(),
        max_agent_loops=int(os.getenv("MAX_AGENT_LOOPS", "3")),
        target_duration_seconds=int(os.getenv("TARGET_DURATION_SECONDS", "40")),
        fps=int(os.getenv("FPS", "30")),
        width=int(os.getenv("WIDTH", "1080")),
        height=int(os.getenv("HEIGHT", "1920")),
        scene_interval_seconds=int(os.getenv("SCENE_INTERVAL_SECONDS", "5")),
        transition_seconds=float(os.getenv("TRANSITION_SECONDS", "0.35")),
    )


def _read_script(script_file: Path) -> str:
    if not script_file.exists():
        raise FileNotFoundError(f"Script file not found: {script_file}")
    return script_file.read_text(encoding="utf-8").lstrip("\ufeff").strip()


def run_pipeline(script_text: str, config: PipelineConfig, output_dir: Path) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    if not any([config.tmdb_api_key, config.pixabay_api_key, config.pexels_api_key]):
        print(
            "[warn] No TMDB/PIXABAY/PEXELS API keys found. "
            "Using placeholder visuals."
        )

    coach = ContentCoachAgent(config)
    builder = VideoBuilderAgent(config)
    reviewer = VideoReviewerAgent(config)

    print("[1/4] Content coach loop...")
    coached = coach.improve_until_threshold(script_text, threshold=8.0)
    (output_dir / "final_script.txt").write_text(coached.final_script, encoding="utf-8")

    print("[2/4] Video build loop...")
    build_result = None
    review_result = None
    for attempt in range(1, config.max_agent_loops + 1):
        print(f"  - Build attempt {attempt}")
        build_result = builder.build(coached.final_script, output_dir)

        print(f"[3/4] Review attempt {attempt}...")
        review_result = reviewer.review(build_result.plan)
        (output_dir / "review_report.json").write_text(
            json.dumps(review_result.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        if review_result.approved:
            break

        # Feed reviewer feedback into next build iteration
        builder.set_feedback(review_result.feedback)

    if build_result is None or review_result is None:
        raise RuntimeError("Pipeline failed before producing any build output.")

    (output_dir / "production_plan.json").write_text(
        json.dumps(build_result.plan.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return {
        "coaching_score": coached.final_score,
        "approved": review_result.approved,
        "final_video": str(build_result.video_path),
        "review_score": review_result.score,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="AgenticAI Shorts MVP")
    parser.add_argument(
        "--script-file",
        required=True,
        type=Path,
        help="Path to input script text file",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/output"),
        help="Output directory",
    )
    args = parser.parse_args()

    config = _load_config()
    script_text = _read_script(args.script_file)
    result = run_pipeline(script_text, config=config, output_dir=args.output_dir)

    print("[4/4] Done")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
