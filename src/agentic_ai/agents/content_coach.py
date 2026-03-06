from __future__ import annotations

import re
from typing import List

from ..models import CoachedScriptResult, PipelineConfig


class ContentCoachAgent:
    def __init__(self, config: PipelineConfig) -> None:
        self.config = config

    def improve_until_threshold(self, script: str, threshold: float = 8.0) -> CoachedScriptResult:
        initial = self._score(script)
        current = script
        notes: List[str] = []
        score = initial

        for _ in range(self.config.max_agent_loops):
            if score >= threshold:
                break
            rewrite_notes, current = self._rewrite(current)
            notes.extend(rewrite_notes)
            score = self._score(current)

        return CoachedScriptResult(
            initial_score=initial,
            final_score=score,
            notes=notes,
            final_script=current,
        )

    def _score(self, script: str) -> float:
        lines = [ln.strip() for ln in script.splitlines() if ln.strip()]
        text = " ".join(lines).lower()

        hook_score = 2.5 if any(k in text for k in ["hook", "?", "pause"]) else 1.0
        structure_score = min(2.5, len(lines) / 5)
        rhythm_score = 2.5 if re.search(r"\b(pause|close|middle|punch)\b", text) else 1.0
        clarity_score = 2.5 if len(text) > 120 else 1.0

        return round(hook_score + structure_score + rhythm_score + clarity_score, 2)

    def _rewrite(self, script: str) -> tuple[list[str], str]:
        notes: list[str] = []
        revised = script

        if "Hook" not in revised:
            notes.append("Added explicit hook section for short retention.")
            revised = "Hook (0-5 sec):\n" + revised

        if "Close" not in revised:
            notes.append("Added close section for strong ending.")
            revised += "\n\nClose (35-40 sec):\nEnd with one memorable line."

        if "Pause" not in revised and "pause" not in revised:
            notes.append("Inserted pause markers for voice pacing.")
            revised = revised.replace(". ", ".\n\nPause.\n\n", 1)

        return notes, revised
