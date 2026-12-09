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
