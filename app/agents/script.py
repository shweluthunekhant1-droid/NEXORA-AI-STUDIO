"""Deterministic, editable script and subtitle draft builder.

This module formats user-authored project/scene information. It does not claim
to translate, invent story facts, or call a language model.
"""
from datetime import datetime, timezone


def _srt_time(seconds: float) -> str:
    total_ms = max(0, round(seconds * 1000))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, milliseconds = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d},{milliseconds:03d}"


def build_script(project: dict) -> dict:
    scenes = project.get("scenes") or []
    narration = []
    subtitles = []
    cursor = 0.0

    for index, scene in enumerate(scenes, start=1):
        duration = int(scene.get("duration_seconds", 5))
        if duration < 1 or duration > 30:
            raise ValueError(f"Scene {index} duration must be between 1 and 30 seconds.")

        purpose = str(scene.get("purpose") or f"Scene {index}").strip()
        visual = str(scene.get("visual") or "").strip()
        if not visual:
            raise ValueError(f"Scene {index} needs a visual description.")

        # Keep the user's own wording; this is a production draft, not AI copywriting.
        line = str(scene.get("narration_text") or f"{purpose}. {visual}").strip()
        subtitle_line = str(scene.get("subtitle_text") or visual).strip()
        narration.append({
            "scene": int(scene.get("scene", index)),
            "start_seconds": cursor,
            "end_seconds": cursor + duration,
            "text": line,
            "source": "user_authored" if scene.get("narration_text") else "scene_metadata",
        })
        subtitles.append({
            "scene": int(scene.get("scene", index)),
            "start_seconds": cursor,
            "end_seconds": cursor + duration,
            "text": subtitle_line,
            "source": "user_authored" if scene.get("subtitle_text") else "scene_metadata",
        })
        cursor += duration

    return {
        "status": "draft",
        "title": str(project.get("title") or "Untitled"),
        "language": str(project.get("language") or "en"),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "generation_mode": "scene_metadata_formatting",
        "requires_human_review": True,
        "notice": (
            "Draft assembled from your existing scene descriptions. "
            "No automatic translation or language-model generation was performed. User-provided localized text is preserved."
        ),
        "total_duration_seconds": cursor,
        "narration": narration,
        "subtitles": subtitles,
    }


def to_srt(script: dict) -> str:
    blocks = []
    for index, cue in enumerate(script.get("subtitles") or [], start=1):
        start = _srt_time(float(cue["start_seconds"]))
        end = _srt_time(float(cue["end_seconds"]))
        text = str(cue.get("text") or "").replace("\r", " ").strip()
        text = " ".join(text.splitlines())
        blocks.append(f"{index}\n{start} --> {end}\n{text}")
    return "\n\n".join(blocks) + ("\n" if blocks else "")
