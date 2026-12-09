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

def create_plan(title: str, idea: str, language: str = "en"):
    scenes = [
        {
            "scene": 1,
            "purpose": "Opening",
            "visual": f"Establish the world of: {idea}",
            "duration_seconds": 5
        },
        {
            "scene": 2,
            "purpose": "Main story",
            "visual": "Show the central idea with cinematic visuals",
            "duration_seconds": 8
        },
        {
            "scene": 3,
            "purpose": "Ending",
            "visual": "Close with a memorable final shot",
            "duration_seconds": 5
        }
    ]

    return {
        "title": title,
        "idea": idea,
        "language": language,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "draft",
        "agents": list(AGENTS.keys()),
        "scenes": scenes,
        "generation": {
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
                "output": f"Reviewed {len(scenes)} scene(s)."
            },
            "script": {
                "status": "draft_available" if project.get("script") else "draft_generator_ready",
                "output": "Editable scene-derived narration and timed subtitles are available; AI copywriting and translation are not connected."
            },
            "visual": {
                "status": "provider_required",
                "output": "Image, video, voice and music generation providers are not connected."
            },
            "editor": {
                "status": "ready" if render_ready else "needs_attention",
                "output": "Local FFmpeg render is available." if render_ready else "Resolve scene validation and rendering requirements."
            }
        },
        "quality_check": {
            "scene_count": len(scenes),
            "valid_scene_count": len(valid_scenes),
            "ffmpeg_available": bool(ffmpeg_available),
            "render_ready": render_ready,
            "warnings": warnings
        },
        "next_action": "Connect an approved media provider for AI generation." if render_ready else "Fix the listed warnings before rendering."
    }
