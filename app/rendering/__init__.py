import json
import os
import re
import shutil
import subprocess
import uuid
from pathlib import Path

from app.media import AUDIO_TYPES

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("NEXORA_DATA_DIR", str(ROOT / "data"))).expanduser()
PROJECTS = DATA_DIR / "projects"
ASSETS = DATA_DIR / "assets"
EXPORTS = Path(os.environ.get("NEXORA_EXPORTS_DIR", str(DATA_DIR / "exports"))).expanduser()

OUTPUT_FORMATS = {
    "tiktok_reels": (720, 1280),
    "youtube_shorts": (720, 1280),
    "youtube_standard": (1280, 720),
    "facebook_reels": (720, 1280),
    "facebook_feed_square": (720, 720),
    "facebook_feed_portrait": (864, 1080),
}


def output_dimensions(platform_format="youtube_standard"):
    """Return a validated width/height pair for a creator-platform preset."""
    try:
        return OUTPUT_FORMATS[platform_format]
    except (KeyError, TypeError):
        raise ValueError("Unsupported platform format") from None


PALETTES = [
    ("0x101B32", "0xD6B875"),
    ("0x171525", "0xA99BEF"),
    ("0x28201D", "0xE6A66F"),
    ("0x102523", "0x72D6BC"),
    ("0x201629", "0xE59BB7"),
]


def _resolve_font(language="en"):
    """Prefer an installed font with glyph coverage for the requested language."""
    tag = str(language or "en").strip().lower().split("-", 1)[0]
    if not re.fullmatch(r"[a-z]{2,3}", tag):
        tag = "en"

    for pattern in (f":lang={tag}", "DejaVu Sans"):
        try:
            match = subprocess.run(
                ["fc-match", "-f", "%{file}", pattern],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        candidate = match.stdout.strip()
        if match.returncode == 0 and candidate and Path(candidate).is_file():
            return candidate

    raise RuntimeError(
        f"No usable font found for language '{tag}'. Install fontconfig and a font "
        "with the required script coverage (DejaVu Sans is the fallback)."
    )


def _subtitle_drawtext_filter(font, subtitle_file):
    """Build an FFmpeg subtitle overlay using a UTF-8 text file."""
    return (
        f",drawtext=fontfile={font}:textfile={subtitle_file}:"
        "expansion=none:fontcolor=white:fontsize=30:"
        "line_spacing=8:x=(w-text_w)/2:y=h-text_h-64:"
        "box=1:boxcolor=black@0.78:boxborderw=16"
    )


def _track_volume(track_name, has_voiceover):
    if track_name == "voiceover":
        return "1.0"
    return "0.18" if has_voiceover else "1.0"


def run_ffmpeg(command):
    result = subprocess.run(
        command, capture_output=True, text=True, timeout=240
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr[-3000:])
    return result



def build_render_readiness(project_id, project, include_audio=True):
    """Inspect project-owned scene and audio assets before final film rendering."""
    try:
        safe_id = str(uuid.UUID(project_id))
    except (ValueError, TypeError, AttributeError):
        raise ValueError("Invalid project ID") from None

    scenes = project.get("scenes") if isinstance(project, dict) else None
    scenes = scenes if isinstance(scenes, list) else []
    video_count = 0
    ai_video_count = 0
    image_count = 0
    missing_scenes = []
    subtitle_count = 0
    duration_seconds = 0

    for index, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            missing_scenes.append(index + 1)
            continue
        number = scene.get("scene", index + 1)
        try:
            number = int(number)
        except (TypeError, ValueError):
            number = index + 1
        try:
            duration_seconds += max(1, min(int(scene.get("duration_seconds", 5)), 30))
        except (TypeError, ValueError):
            duration_seconds += 5

        subtitle = scene.get("subtitle_text") or scene.get("visual")
        if isinstance(subtitle, str) and subtitle.strip():
            subtitle_count += 1

        video_ref = scene.get("video")
        video_match = re.fullmatch(
            rf"/projects/{re.escape(safe_id)}/video-assets/([a-f0-9]{{32}}\.(?:mp4|mov|webm|mkv))",
            video_ref if isinstance(video_ref, str) else "",
        )
        if video_match and (ASSETS / safe_id / video_match.group(1)).is_file():
            video_count += 1
            if scene.get("video_source") == "wan2.2":
                ai_video_count += 1
            continue

        image_ref = scene.get("image")
        image_match = re.fullmatch(
            rf"/projects/{re.escape(safe_id)}/assets/([a-f0-9]{{32}}\.(?:jpg|png|webp))",
            image_ref if isinstance(image_ref, str) else "",
        )
        if image_match and (ASSETS / safe_id / image_match.group(1)).is_file():
            image_count += 1
        else:
            missing_scenes.append(number)

    audio_tracks = []
    if include_audio:
        audio = project.get("audio") if isinstance(project, dict) else {}
        audio = audio if isinstance(audio, dict) else {}
        for name in ("voiceover", "music"):
            reference = audio.get(name)
            match = re.fullmatch(
                rf"/projects/{re.escape(safe_id)}/audio-assets/([a-f0-9]{{32}}\.(?:mp3|wav|ogg|flac|m4a|aac))",
                reference if isinstance(reference, str) else "",
            )
            if match and (ASSETS / safe_id / match.group(1)).is_file():
                audio_tracks.append(name)

    if not scenes:
        status = "blocked_no_scenes"
    elif missing_scenes:
        status = "blocked_missing_scene_visuals"
    else:
        status = "ready"

    if ai_video_count == len(scenes) and scenes:
        output_mode = "ai_video_film"
    elif video_count == len(scenes) and scenes:
        output_mode = "video_film"
    elif video_count and image_count:
        output_mode = "mixed_video_and_image_slideshow"
    elif video_count:
        output_mode = "video_film"
    elif image_count:
        output_mode = "image_slideshow"
    else:
        output_mode = "no_visual_assets"

    warnings = []
    if status == "ready" and image_count:
        warnings.append("Some scenes use still images; those sections will be animated as a slideshow, not generated motion video.")
    if status == "ready" and video_count and ai_video_count < video_count:
        warnings.append("Some video clips are uploaded or have unknown origin; they are not counted as Wan-generated AI video.")
    if status == "ready" and not audio_tracks and include_audio:
        warnings.append("No valid project voiceover or music track was found; the MP4 will have no audio track.")
    if status == "ready" and subtitle_count < len(scenes):
        warnings.append("Some scenes have no subtitle or visual text to burn in.")
    return {
        "status": status,
        "can_render": status == "ready",
        "scene_count": len(scenes),
        "video_scene_count": video_count,
        "ai_video_scene_count": ai_video_count,
        "image_scene_count": image_count,
        "missing_scene_numbers": sorted(set(missing_scenes)),
        "subtitle_scene_count": subtitle_count,
        "audio_tracks_available": audio_tracks,
        "duration_seconds": duration_seconds,
        "output_mode": output_mode,
        "warnings": warnings,
    }


def verify_rendered_video(output, require_audio=False):
    """Use ffprobe to verify that a rendered export is a playable MP4."""
    output = Path(output)
    if not output.is_file() or output.stat().st_size <= 0:
        raise RuntimeError("Rendered MP4 is missing or empty.")
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise RuntimeError("ffprobe is required to verify the final MP4.")
    try:
        result = subprocess.run(
            [
                ffprobe, "-v", "error",
                "-show_entries", "format=duration,size:stream=codec_type,codec_name,width,height",
                "-of", "json", str(output),
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError("ffprobe could not inspect the rendered MP4.") from exc
    if result.returncode != 0:
        raise RuntimeError("ffprobe rejected the rendered MP4: " + (result.stderr or "")[-1000:])
    try:
        payload = json.loads(result.stdout)
    except (TypeError, ValueError) as exc:
        raise RuntimeError("ffprobe returned invalid media metadata.") from exc
    streams = payload.get("streams") if isinstance(payload, dict) else None
    streams = streams if isinstance(streams, list) else []
    video_streams = [item for item in streams if isinstance(item, dict) and item.get("codec_type") == "video"]
    audio_streams = [item for item in streams if isinstance(item, dict) and item.get("codec_type") == "audio"]
    media_format = payload.get("format") if isinstance(payload, dict) else {}
    media_format = media_format if isinstance(media_format, dict) else {}
    try:
        duration = float(media_format.get("duration", 0) or 0)
        size_bytes = int(media_format.get("size", output.stat().st_size) or output.stat().st_size)
    except (TypeError, ValueError) as exc:
        raise RuntimeError("ffprobe returned invalid duration or file size.") from exc
    if not video_streams or duration <= 0 or size_bytes <= 0:
        raise RuntimeError("Final MP4 has no valid video stream, duration, or file size.")
    if require_audio and not audio_streams:
        raise RuntimeError("An audio track was required, but the final MP4 contains no audio stream.")
    video = video_streams[0]
    return {
        "verified": True,
        "container": "mp4",
        "video_codec": video.get("codec_name"),
        "width": video.get("width"),
        "height": video.get("height"),
        "duration_seconds": round(duration, 3),
        "size_bytes": size_bytes,
        "has_audio": bool(audio_streams),
        "audio_codecs": [item.get("codec_name") for item in audio_streams],
    }


def render_project(project_id, include_audio=True, style="cinematic", burn_subtitles=False, platform_format="youtube_standard"):
    safe_id = str(uuid.UUID(project_id))
    source = PROJECTS / f"{safe_id}.json"
    if not source.is_file():
        raise FileNotFoundError("Project not found")

    if style not in {"cinematic", "documentary", "clean", "trailer", "anime", "noir"}:
        raise ValueError("Unsupported video style")
    width, height = output_dimensions(platform_format)

    project = json.loads(source.read_text(encoding="utf-8"))
    scenes = project.get("scenes", [])
    if not scenes:
        raise RuntimeError("Project has no scenes")

    output_settings = project.get("output_settings") or {}
    requested_language = output_settings.get("subtitle_language", "same")
    if requested_language in (None, "", "same"):
        requested_language = project.get("language", "en")
    font = _resolve_font(requested_language)

    EXPORTS.mkdir(parents=True, exist_ok=True)
    work = EXPORTS / ".render_work" / safe_id
    work.mkdir(parents=True, exist_ok=True)

    clips = []

    for index, scene in enumerate(scenes):
        duration = max(1, min(int(scene.get("duration_seconds", 5)), 30))
        number = int(scene.get("scene", index + 1))
        purpose = str(scene.get("purpose", "Scene"))
        visual = str(scene.get("visual", ""))
        background, accent = PALETTES[index % len(PALETTES)]

        text_file = work / f"scene_{index + 1}.txt"
        subtitle_file = work / f"subtitle_{index + 1}.txt"
        clip = work / f"scene_{index + 1}.mp4"

        subtitle_line = str(scene.get("subtitle_text") or visual).strip()
        subtitle_file.write_text(subtitle_line, encoding="utf-8")

        text_file.write_text(
            f"NEXORA AI STUDIO\nSCENE {number:02d}\n"
            f"{purpose}\n\n{visual}",
            encoding="utf-8"
        )

        video_path = None
        video_ref = scene.get("video")
        if isinstance(video_ref, str):
            video_match = re.fullmatch(
                rf"/projects/{re.escape(safe_id)}/video-assets/"
                r"([a-f0-9]{32}\.(?:mp4|mov|webm|mkv))",
                video_ref
            )
            if video_match:
                candidate = ASSETS / safe_id / video_match.group(1)
                if candidate.is_file():
                    video_path = candidate

        image_path = None
        image_ref = scene.get("image")
        if isinstance(image_ref, str):
            match = re.fullmatch(
                rf"/projects/{re.escape(safe_id)}/assets/"
                r"([a-f0-9]{32}\.(?:jpg|png|webp))",
                image_ref
            )
            if match:
                candidate = ASSETS / safe_id / match.group(1)
                if candidate.is_file():
                    image_path = candidate

        fade_duration = min(0.65, duration / 3)
        fade_out_start = max(0, duration - fade_duration)

        style_filters = {
            "cinematic": f"zoompan=z='min(zoom+0.0005,1.08)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={width}x{height}:fps=24,eq=contrast=1.12:saturation=0.88:gamma=0.98,vignette=PI/5",
            "documentary": "eq=contrast=1.04:saturation=1.05",
            "clean": "eq=contrast=1.02:saturation=1.0",
            "trailer": f"zoompan=z='min(zoom+0.0007,1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={width}x{height}:fps=24,eq=contrast=1.22:saturation=1.12,vignette=PI/4",
            "anime": "eq=contrast=1.12:saturation=1.35",
            "noir": "hue=s=0,eq=contrast=1.25:brightness=-0.02"
        }
        vf = (
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},"
            f"{style_filters[style]},"
            f"drawbox=x=0:y=0:w=iw:h=10:color={accent}:t=fill,"
            f"drawbox=x=0:y=ih-10:w=iw:h=10:color={accent}:t=fill,"
            f"drawbox=x=90:y=90:w=iw-180:h=ih-180:"
            f"color={accent}@0.18:t=3,"
            f"drawbox=x='mod(t*95\\,iw+420)-420':"
            f"y=130:w=420:h=3:color={accent}@0.65:t=fill,"
            f"drawbox=x=100:y=ih-150:w=iw-200:h=2:"
            f"color={accent}@0.35:t=fill,"
            f"drawtext=fontfile={font}:textfile={text_file}:"
            "expansion=none:fontcolor=white:fontsize=38:"
            "line_spacing=18:x=(w-text_w)/2:y=(h-text_h)/2:"
            "box=1:boxcolor=black@0.45:boxborderw=32"
        )
        if burn_subtitles:
            vf += _subtitle_drawtext_filter(font, subtitle_file)
        vf += (
            f",fade=t=in:st=0:d={fade_duration},"
            f"fade=t=out:st={fade_out_start}:d={fade_duration}"
        )

        if video_path:
            input_args = ["-stream_loop", "-1", "-i", str(video_path)]
        elif image_path:
            input_args = [
                "-loop", "1", "-framerate", "24",
                "-i", str(image_path)
            ]
        else:
            input_args = [
                "-f", "lavfi", "-i",
                f"color=c={background}:s={width}x{height}:r=24:d={duration}"
            ]

        command = [
            "ffmpeg", "-y",
            *input_args,
            "-vf", vf,
            "-t", str(duration),
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "25",
            "-pix_fmt", "yuv420p",
            "-an",
            "-threads", "2",
            str(clip)
        ]

        run_ffmpeg(command)
        clips.append(clip)

    concat_file = work / "concat.txt"
    concat_file.write_text(
        "".join(f"file '{clip.as_posix()}'\n" for clip in clips),
        encoding="utf-8"
    )

    variant = "with-audio" if include_audio else "video-only"
    output = EXPORTS / f"{safe_id}-{variant}.mp4"
    audio_tracks = (project.get("audio") or {}) if include_audio else {}
    resolved_audio = []
    for track_name in ("voiceover", "music"):
        audio_ref = audio_tracks.get(track_name)
        if not isinstance(audio_ref, str):
            continue
        match = re.fullmatch(
            rf"/projects/{re.escape(safe_id)}/audio-assets/"
            r"([a-f0-9]{32}\.(?:mp3|wav|ogg|flac|m4a|aac))",
            audio_ref
        )
        if not match:
            continue
        candidate = ASSETS / safe_id / match.group(1)
        if candidate.is_file():
            resolved_audio.append((track_name, candidate))

    silent_output = work / "silent.mp4" if resolved_audio else output
    run_ffmpeg([
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", str(concat_file),
        "-c", "copy",
        "-movflags", "+faststart",
        str(silent_output)
    ])

    if resolved_audio:
        total_duration = sum(
            max(1, min(int(scene.get("duration_seconds", 5)), 30))
            for scene in scenes
        )
        filters = []
        labels = []
        command = ["ffmpeg", "-y", "-i", str(silent_output)]
        has_voiceover = any(name == "voiceover" for name, _ in resolved_audio)
        for input_index, (track_name, audio_path) in enumerate(resolved_audio, start=1):
            command.extend(["-i", str(audio_path)])
            label = f"track{input_index}"
            volume = _track_volume(track_name, has_voiceover)
            filters.append(
                f"[{input_index}:a]aresample=async=1:first_pts=0,"
                f"volume={volume},apad,atrim=duration={total_duration}[{label}]"
            )
            labels.append(f"[{label}]")

        filters.append(
            f"{''.join(labels)}amix=inputs={len(labels)}:duration=longest:"
            "dropout_transition=2,alimiter=limit=0.95[aout]"
        )
        command.extend([
            "-filter_complex", ";".join(filters),
            "-map", "0:v:0",
            "-map", "[aout]",
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "160k",
            "-t", str(total_duration),
            "-movflags", "+faststart",
            str(output)
        ])
        run_ffmpeg(command)

    return output



def render_audio_mix(project_id):
    safe_id = str(uuid.UUID(project_id))
    source = PROJECTS / f"{safe_id}.json"
    if not source.is_file():
        raise FileNotFoundError("Project not found")

    project = json.loads(source.read_text(encoding="utf-8"))
    tracks = project.get("audio") or {}
    resolved = []
    for track_name in ("voiceover", "music"):
        audio_ref = tracks.get(track_name)
        if not isinstance(audio_ref, str):
            continue
        match = re.fullmatch(
            rf"/projects/{re.escape(safe_id)}/audio-assets/"
            r"([a-f0-9]{32}\.(?:mp3|wav|ogg|flac|m4a|aac))",
            audio_ref
        )
        if not match:
            continue
        candidate = ASSETS / safe_id / match.group(1)
        if candidate.is_file():
            resolved.append((track_name, candidate))

    if not resolved:
        raise RuntimeError("Upload a voiceover or music track before exporting audio")

    EXPORTS.mkdir(parents=True, exist_ok=True)
    output = EXPORTS / f"{safe_id}-audio-mix.m4a"
    command = ["ffmpeg", "-y"]
    filters = []
    labels = []
    has_voiceover = any(name == "voiceover" for name, _ in resolved)
    for input_index, (track_name, audio_path) in enumerate(resolved):
        command.extend(["-i", str(audio_path)])
        label = f"track{input_index}"
        volume = _track_volume(track_name, has_voiceover)
        filters.append(
            f"[{input_index}:a]aresample=async=1:first_pts=0,"
            f"volume={volume}[{label}]"
        )
        labels.append(f"[{label}]")

    filters.append(
        f"{''.join(labels)}amix=inputs={len(labels)}:duration=longest:"
        "dropout_transition=2,alimiter=limit=0.95[aout]"
    )
    command.extend([
        "-filter_complex", ";".join(filters),
        "-map", "[aout]",
        "-c:a", "aac",
        "-b:a", "192k",
        "-movflags", "+faststart",
        str(output)
    ])
    run_ffmpeg(command)
    return output
