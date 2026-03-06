# AgenticAI Shorts MVP

Personal-use multi-agent pipeline to create a 40-second YouTube Short draft from a script.

## What it does
- Agent 1 (`content_coach`): scores and improves script structure for Shorts.
- Agent 2 (`video_builder`): searches copyright-safe assets (Pixabay/Pexels), builds visual plan, renders video timeline.
- Agent 3 (`video_reviewer`): reviews pacing and alignment; requests rebuild loop until pass.
- Exports vertical `1080x1920` MP4 for voice-over overlay.

## Safety / Copyright
This MVP only uses sources intended for reusable media:
- Pixabay API (free assets with Pixabay license)
- Pexels API (free assets with Pexels license)

Do **not** scrape random Google Images for production use.
Watermarked assets are rejected by metadata heuristics; the app does not remove watermarks.

## Prerequisites
1. Python 3.11+
2. FFmpeg installed and available in PATH
3. Optional API keys:
   - `PIXABAY_API_KEY`
   - `PEXELS_API_KEY`
   - `TMDB_API_KEY` (recommended for movie posters)

If keys are not set, pipeline still runs using placeholder slides.

## Install
```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Configure
Copy env template and edit:
```bash
copy .env.example .env
```

## Run
```bash
python -m src.agentic_ai.app --script-file data/input/sample_script.txt
```

Outputs:
- `data/output/final_script.txt`
- `data/output/production_plan.json`
- `data/output/review_report.json`
- `data/output/short_draft.mp4`

## Notes
- This is an MVP optimized for speed (24-48h build scope).
- Add your own voice-over in post or extend pipeline with TTS.
