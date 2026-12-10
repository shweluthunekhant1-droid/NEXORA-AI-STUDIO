"""Private Supabase Storage adapter for NEXORA media assets.

The filesystem remains the default. Cloud mode uses only the server-side
Supabase secret key and a private bucket; no public URLs are generated.
"""
import json
import os
import re
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
import uuid

from app import persistence

MAX_OBJECT_SIZE = 50 * 1024 * 1024
ASSET_NAME = re.compile(r"^[a-f0-9]{32}\.(?:jpg|png|webp|mp4|mov|webm|mkv|mp3|wav|ogg|flac|m4a|aac)$")
ASSET_URLS = (
    ("image", re.compile(r"^/projects/([0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})/assets/([a-f0-9]{32}\.(?:jpg|png|webp))$")),
    ("video", re.compile(r"^/projects/([0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})/video-assets/([a-f0-9]{32}\.(?:mp4|mov|webm|mkv))$")),
    ("audio", re.compile(r"^/projects/([0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})/audio-assets/([a-f0-9]{32}\.(?:mp3|wav|ogg|flac|m4a|aac))$")),
)


class StorageError(RuntimeError):
    """Safe storage error that never includes credentials or response bodies."""


def _config():
    base, key = persistence._config()
    bucket = os.environ.get("SUPABASE_STORAGE_BUCKET", "nexora-private").strip()
    if not bucket or "/" in bucket:
        raise StorageError("Invalid SUPABASE_STORAGE_BUCKET setting.")
    return base, key, bucket


def _object_url(base, bucket, project_id, filename):
    return (
        f"{base}/storage/v1/object/{bucket}/"
        f"{quote(project_id, safe='')}/{quote(filename, safe='')}"
    )


def health_check():
    """Verify access to the configured private bucket without writing an object."""
    base, key, bucket = _config()
    request = Request(
        f"{base}/storage/v1/bucket/{quote(bucket, safe='')}",
        headers={
            "apikey": key,
            **({"Authorization": "Bearer " + key} if not key.startswith("sb_secret_") else {}),
        },
        method="GET",
    )
    try:
        with urlopen(request, timeout=15) as response:
            response.read(4096)
    except HTTPError as exc:
        raise StorageError(f"Private bucket health check failed (HTTP {exc.code}).") from None
    except (URLError, TimeoutError, OSError):
        raise StorageError("Private media storage is temporarily unreachable.") from None
    return True


def upload_object(project_id, filename, data, content_type):
    if not persistence.supabase_enabled():
        return None
    try:
        safe_id = str(uuid.UUID(project_id))
    except (ValueError, TypeError, AttributeError):
        raise StorageError("Invalid project ID for media storage.") from None
    if not ASSET_NAME.fullmatch(str(filename)):
        raise StorageError("Invalid media filename.")
    if not isinstance(data, bytes) or not data:
        raise StorageError("Media upload is empty or invalid.")
    if len(data) > MAX_OBJECT_SIZE:
        raise StorageError("Supabase private Storage limit is 50 MiB per file.")
    base, key, bucket = _config()
    request = Request(
        _object_url(base, bucket, safe_id, filename),
        data=data,
        headers={
            "apikey": key,
            **({"Authorization": "Bearer " + key} if not key.startswith("sb_secret_") else {}),
            "Content-Type": content_type,
            "x-upsert": "true",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=60) as response:
            response.read()
    except HTTPError as exc:
        raise StorageError(f"Private media upload failed (HTTP {exc.code}).") from None
    except (URLError, TimeoutError, OSError):
        raise StorageError("Private media storage is temporarily unreachable.") from None
    return f"{safe_id}/{filename}"


def download_object(project_id, filename):
    if not persistence.supabase_enabled():
        raise StorageError("Cloud media storage is not enabled.")
    try:
        safe_id = str(uuid.UUID(project_id))
    except (ValueError, TypeError, AttributeError):
        raise StorageError("Invalid project ID for media storage.") from None
    if not ASSET_NAME.fullmatch(str(filename)):
        raise StorageError("Invalid media filename.")
    base, key, bucket = _config()
    url = _object_url(base, bucket, safe_id, filename).replace(
        "/storage/v1/object/", "/storage/v1/object/authenticated/", 1
    )
    request = Request(
        url,
        headers={
            "apikey": key,
            **({"Authorization": "Bearer " + key} if not key.startswith("sb_secret_") else {}),
        },
        method="GET",
    )
    try:
        with urlopen(request, timeout=60) as response:
            data = response.read(MAX_OBJECT_SIZE + 1)
    except HTTPError as exc:
        if exc.code == 404:
            raise StorageError("Cloud media file was not found.") from None
        raise StorageError(f"Private media download failed (HTTP {exc.code}).") from None
    except (URLError, TimeoutError, OSError):
        raise StorageError("Private media storage is temporarily unreachable.") from None
    if len(data) > MAX_OBJECT_SIZE:
        raise StorageError("Cloud media object exceeds the 50 MiB safety limit.")
    return data


def materialize_project_assets(project, assets_dir):
    """Download referenced cloud assets into the renderer's local work directory."""
    if not persistence.supabase_enabled():
        return 0
    project_id = str(project.get("id", ""))
    try:
        safe_id = str(uuid.UUID(project_id))
    except (ValueError, TypeError, AttributeError):
        raise StorageError("Invalid project ID in stored project data.") from None
    references = []
    for scene in project.get("scenes", []):
        for kind, pattern in ASSET_URLS[:2]:
            value = scene.get("image" if kind == "image" else "video")
            if isinstance(value, str):
                match = pattern.fullmatch(value)
                if match and str(uuid.UUID(match.group(1))) == safe_id:
                    references.append(match.group(2))
    audio = project.get("audio") or {}
    for value in audio.values():
        if isinstance(value, str):
            match = ASSET_URLS[2][1].fullmatch(value)
            if match and str(uuid.UUID(match.group(1))) == safe_id:
                references.append(match.group(2))
    folder = Path(assets_dir) / safe_id
    folder.mkdir(parents=True, exist_ok=True)
    downloaded = 0
    for filename in dict.fromkeys(references):
        destination = folder / filename
        if destination.is_file():
            continue
        data = download_object(safe_id, filename)
        temp = destination.with_suffix(destination.suffix + ".part")
        temp.write_bytes(data)
        temp.replace(destination)
        downloaded += 1
    return downloaded


def delete_object(project_id, filename):
    """Remove one object from the private bucket using the Storage remove API."""
    if not persistence.supabase_enabled():
        raise StorageError("Cloud media storage is not enabled.")
    try:
        safe_id = str(uuid.UUID(project_id))
    except (ValueError, TypeError, AttributeError):
        raise StorageError("Invalid project ID for media storage.") from None
    if not ASSET_NAME.fullmatch(str(filename)):
        raise StorageError("Invalid media filename.")
    base, key, bucket = _config()
    body = json.dumps({"prefixes": [f"{safe_id}/{filename}"]}).encode("utf-8")
    request = Request(
        f"{base}/storage/v1/object/{quote(bucket, safe='')}",
        data=body,
        headers={
            "apikey": key,
            **({"Authorization": "Bearer " + key} if not key.startswith("sb_secret_") else {}),
            "Content-Type": "application/json",
        },
        method="DELETE",
    )
    try:
        with urlopen(request, timeout=30) as response:
            response.read()
    except HTTPError as exc:
        if exc.code != 404:
            raise StorageError(f"Private media deletion failed (HTTP {exc.code}).") from None
    except (URLError, TimeoutError, OSError):
        raise StorageError("Private media storage is temporarily unreachable.") from None
    return True
