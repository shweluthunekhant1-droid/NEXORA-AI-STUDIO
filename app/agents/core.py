import re
from datetime import datetime, timezone

AGENTS = {
    "director": {
        "name": "Director Agent",
        "role": "Concept, scene planning, visual style and mood"
    },
    "script": {
        "name": "Script Agent",
        "role": "Scripts, voice-over and subtitles"
    },
    "visual": {
        "name": "Visual/Media Agent",
        "role": "Image, video, voice and music provider coordination"
    },
    "editor": {
        "name": "Editor & QA Agent",
        "role": "Scene assembly, audio sync, subtitles and quality checks"
    }
}


def _split_story(idea: str, max_scenes: int = 12) -> list[str]:
    """Split a creator's story into editable scene beats without losing Burmese text."""
    source = str(idea or "").strip()
    if not source:
        return []

    parts = [
        item.strip()
        for item in re.split(r"(?<=[။!?])\s*|[\r\n]+", source)
        if item.strip()
    ]

    # Long single-paragraph stories still become manageable scene beats.
    beats = []
    for part in parts:
        if len(part) <= 280:
            beats.append(part)
            continue
        words = part.split()
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if len(candidate) > 240 and current:
                beats.append(current)
                current = word
            else:
                current = candidate
        if current:
            beats.append(current)

    return beats[:max_scenes]


def create_plan(title: str, idea: str, language: str = "en"):
    """Create an editable scene plan from the user's actual story text.

    This is deterministic story segmentation, not AI writing or media generation.
    """
    beats = _split_story(idea)
    is_burmese = str(language or "").lower().split("-", 1)[0] == "my"
    purposes = (
        ["အစပိုင်း", "ဇာတ်လမ်းတိုးတက်မှု", "အဓိကဖြစ်ရပ်", "အဆုံးသတ်"]
        if is_burmese
        else ["Opening", "Story development", "Key moment", "Ending"]
    )

    scenes = []
    for index, beat in enumerate(beats, start=1):
        if len(beats) == 1:
            purpose = purposes[0]
        elif index == 1:
            purpose = purposes[0]
        elif index == len(beats):
            purpose = purposes[-1]
        elif index == (len(beats) + 1) // 2:
            purpose = purposes[2]
        else:
            purpose = purposes[1]

        scenes.append({
            "scene": index,
            "purpose": purpose,
            "visual": beat,
            "subtitle_text": beat,
            "narration_text": beat,
            "duration_seconds": 5 if len(beat) < 90 else 7,
        })

    if not scenes:
        scenes = [{
            "scene": 1,
            "purpose": purposes[0],
            "visual": str(idea).strip(),
            "subtitle_text": str(idea).strip(),
            "narration_text": str(idea).strip(),
            "duration_seconds": 5,
        }]

    return {
        "title": title,
        "idea": idea,
        "language": language,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "draft",
        "agents": list(AGENTS.keys()),
        "scenes": scenes,
        "generation": {
            "scene_plan": "story_segmented",
            "image": "not_connected",
            "video": "not_connected",
            "voice": "not_connected",
            "music": "not_connected"
        }
    }


def run_agent_workflow(project: dict, ffmpeg_available: bool = False):
    """Validate a project and report the honest readiness of each production agent."""
    scenes = project.get("scenes") or []
    warnings = []
    valid_scenes = []

    for index, scene in enumerate(scenes, start=1):
        try:
            duration = int(scene.get("duration_seconds", 0))
        except (TypeError, ValueError):
            duration = 0
        visual = str(scene.get("visual") or "").strip()
        if duration < 1 or duration > 30:
            warnings.append(f"Scene {index}: duration must be between 1 and 30 seconds.")
        if not visual:
            warnings.append(f"Scene {index}: visual description is missing.")
        if 1 <= duration <= 30 and visual:
            valid_scenes.append(scene)

    render_ready = bool(scenes) and len(valid_scenes) == len(scenes) and ffmpeg_available
    if not scenes:
        warnings.append("Add at least one scene before rendering.")
    if not ffmpeg_available:
        warnings.append("FFmpeg is not available on this server.")

    return {
        "run_id": __import__("uuid").uuid4().hex,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "pipeline": {
            "director": {
                "status": "completed" if scenes else "blocked",
                "output": f"Prepared {len(scenes)} editable scene beat(s) from the supplied story."
            },
            "script": {
                "status": "draft_available" if project.get("script") else "draft_generator_ready",
                "output": "Editable narration and timed subtitles are prepared from the scene text; no AI copywriting or translation was performed."
            },
            "visual": {
                "status": "provider_required",
                "output": "AI image, video, voice and music generation providers are not connected. Uploaded media can be used in the editor."
            },
            "editor": {
                "status": "ready" if render_ready else "needs_attention",
                "output": "Local FFmpeg render is available." if render_ready else "Resolve scene validation and server rendering requirements."
            }
        },
        "quality_check": {
            "scene_count": len(scenes),
            "valid_scene_count": len(valid_scenes),
            "ffmpeg_available": bool(ffmpeg_available),
            "render_ready": render_ready,
            "warnings": warnings
        },
        "next_action": "Upload or connect visual media, then export the video." if render_ready else "Fix the listed warnings before rendering."
    }
}
