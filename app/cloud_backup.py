"""Encrypted export/restore for NEXORA's Supabase projects and private media."""
import hashlib
import io
import json
import re
import tarfile
import uuid
from datetime import datetime, timezone
from pathlib import PurePosixPath

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from app import persistence, storage

MAGIC = b"NEXORA-CLOUD-BACKUP-V1\n"
FORMAT_VERSION = 1
KDF_ITERATIONS = 390_000
MAX_BACKUP_BYTES = 256 * 1024 * 1024
MAX_PROJECTS = 2000


class CloudBackupError(ValueError):
    """Safe backup error suitable for an authenticated API response."""


def _derive_key(passphrase: str, salt: bytes) -> bytes:
    if not isinstance(passphrase, str) or not 12 <= len(passphrase) <= 256:
        raise CloudBackupError("Backup passphrase must be 12–256 characters.")
    return PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=KDF_ITERATIONS,
    ).derive(passphrase.encode("utf-8"))


def encrypt_archive(archive: bytes, passphrase: str) -> bytes:
    import secrets
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    encrypted = AESGCM(_derive_key(passphrase, salt)).encrypt(nonce, archive, MAGIC)
    return MAGIC + salt + nonce + encrypted


def decrypt_archive(encrypted: bytes, passphrase: str) -> bytes:
    header_size = len(MAGIC) + 16 + 12
    if not isinstance(encrypted, bytes) or len(encrypted) <= header_size or len(encrypted) > MAX_BACKUP_BYTES:
        raise CloudBackupError("Backup file is empty, too large, or has an invalid format.")
    if not encrypted.startswith(MAGIC):
        raise CloudBackupError("This is not a supported NEXORA encrypted backup.")
    offset = len(MAGIC)
    salt, nonce, ciphertext = encrypted[offset:offset + 16], encrypted[offset + 16:header_size], encrypted[header_size:]
    try:
        return AESGCM(_derive_key(passphrase, salt)).decrypt(nonce, ciphertext, MAGIC)
    except InvalidTag:
        raise CloudBackupError("Backup passphrase is incorrect or the file has been modified.") from None


def _project_asset_refs(project: dict):
    project_id = str(uuid.UUID(str(project.get("id", ""))))
    refs = set()
    for scene in project.get("scenes", []):
        for kind, pattern in storage.ASSET_URLS[:2]:
            value = scene.get("image" if kind == "image" else "video")
            if isinstance(value, str):
                match = pattern.fullmatch(value)
                if match and str(uuid.UUID(match.group(1))) == project_id:
                    refs.add((project_id, match.group(2)))
    for value in (project.get("audio") or {}).values():
        if isinstance(value, str):
            match = storage.ASSET_URLS[2][1].fullmatch(value)
            if match and str(uuid.UUID(match.group(1))) == project_id:
                refs.add((project_id, match.group(2)))
    for value in (project.get("render_exports") or {}).values():
        if isinstance(value, str):
            match = re.fullmatch(
                rf"/projects/{re.escape(project_id)}/export-assets/([a-f0-9]{{32}}\.(?:mp4|m4a))",
                value,
            )
            if match:
                refs.add((project_id, match.group(1)))
    return refs


def create_cloud_backup(passphrase: str) -> bytes:
    projects = persistence.list_projects()
    if len(projects) > MAX_PROJECTS:
        raise CloudBackupError("Project count exceeds the cloud backup safety limit.")
    payloads = {}
    project_ids = []
    for project in projects:
        if not isinstance(project, dict):
            raise CloudBackupError("A stored project has an invalid format.")
        try:
            project_id = str(uuid.UUID(str(project.get("id", ""))))
        except (ValueError, TypeError, AttributeError):
            raise CloudBackupError("A stored project has an invalid project ID.") from None
        if project_id in project_ids:
            raise CloudBackupError("Duplicate project IDs were found; backup was stopped.")
        project_ids.append(project_id)
        path = f"projects/{project_id}.json"
        payloads[path] = json.dumps(project, ensure_ascii=False, sort_keys=True).encode("utf-8")

    asset_refs = set()
    for project in projects:
        asset_refs.update(_project_asset_refs(project))
    for project_id, filename in sorted(asset_refs):
        path = f"assets/{project_id}/{filename}"
        payloads[path] = storage.download_object(project_id, filename)
        if len(payloads[path]) > storage.MAX_OBJECT_SIZE:
            raise CloudBackupError("A media object exceeds the supported storage limit.")

    total = sum(len(value) for value in payloads.values())
    if total > MAX_BACKUP_BYTES:
        raise CloudBackupError("Cloud backup exceeds the 256 MiB safety limit.")

    manifest = {
        "format_version": FORMAT_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "project_ids": sorted(project_ids),
        "files": [
            {"path": path, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
            for path, data in sorted(payloads.items())
        ],
    }
    archive_buffer = io.BytesIO()
    with tarfile.open(fileobj=archive_buffer, mode="w:gz") as bundle:
        manifest_bytes = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
        manifest_info = tarfile.TarInfo("manifest.json")
        manifest_info.size, manifest_info.mode = len(manifest_bytes), 0o600
        bundle.addfile(manifest_info, io.BytesIO(manifest_bytes))
        for path, data in sorted(payloads.items()):
            info = tarfile.TarInfo(f"data/{path}")
            info.size, info.mode = len(data), 0o600
            bundle.addfile(info, io.BytesIO(data))
    archive = archive_buffer.getvalue()
    if len(archive) > MAX_BACKUP_BYTES:
        raise CloudBackupError("Compressed cloud backup exceeds the 256 MiB safety limit.")
    return encrypt_archive(archive, passphrase)


def _read_archive(archive: bytes):
    try:
        bundle = tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz")
    except (tarfile.TarError, OSError):
        raise CloudBackupError("Backup archive is damaged or invalid.") from None
    with bundle:
        members = bundle.getmembers()
        by_name = {member.name: member for member in members}
        if len(by_name) != len(members) or "manifest.json" not in by_name:
            raise CloudBackupError("Backup archive has duplicate paths or no manifest.")
        if any(not member.isfile() for member in members):
            raise CloudBackupError("Backup archive contains unsupported file types.")
        manifest_stream = bundle.extractfile(by_name["manifest.json"])
        if manifest_stream is None:
            raise CloudBackupError("Backup manifest cannot be read.")
        try:
            manifest = json.load(manifest_stream)
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise CloudBackupError("Backup manifest is invalid.") from None
        if manifest.get("format_version") != FORMAT_VERSION or not isinstance(manifest.get("files"), list):
            raise CloudBackupError("Unsupported backup format.")
        expected = {"manifest.json"}
        payloads = {}
        total = 0
        for item in manifest["files"]:
            relative = PurePosixPath(str(item.get("path", "")))
            if relative.is_absolute() or not relative.parts or any(part in {"", ".", ".."} for part in relative.parts):
                raise CloudBackupError("Backup contains an unsafe path.")
            path = relative.as_posix()
            if not (path.startswith("projects/") or path.startswith("assets/")):
                raise CloudBackupError("Backup contains an unsupported file path.")
            member_name = f"data/{path}"
            if member_name in expected:
                raise CloudBackupError("Backup manifest contains duplicate files.")
            expected.add(member_name)
            member = by_name.get(member_name)
            if member is None or not member.isfile() or member.size != int(item.get("size", -1)):
                raise CloudBackupError("Backup is missing a file or has an invalid size.")
            stream = bundle.extractfile(member)
            if stream is None:
                raise CloudBackupError("Backup file cannot be read.")
            data = stream.read(MAX_BACKUP_BYTES + 1)
            total += len(data)
            if total > MAX_BACKUP_BYTES or len(data) != member.size:
                raise CloudBackupError("Backup contents exceed safety limits.")
            if hashlib.sha256(data).hexdigest() != item.get("sha256"):
                raise CloudBackupError("Backup checksum verification failed.")
            payloads[path] = data
        if set(by_name) != expected:
            raise CloudBackupError("Backup contains unlisted or unexpected files.")
        return manifest, payloads


def restore_cloud_backup(encrypted: bytes, passphrase: str) -> dict:
    archive = decrypt_archive(encrypted, passphrase)
    manifest, payloads = _read_archive(archive)
    projects = []
    for path, data in payloads.items():
        if path.startswith("projects/"):
            try:
                project = json.loads(data.decode("utf-8"))
                project_id = str(uuid.UUID(str(project.get("id", ""))))
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError, AttributeError):
                raise CloudBackupError("Backup contains invalid project data.") from None
            if path != f"projects/{project_id}.json":
                raise CloudBackupError("Project file path does not match its project ID.")
            projects.append(project)
    project_ids = sorted(str(project["id"]) for project in projects)
    if project_ids != sorted(manifest.get("project_ids", [])):
        raise CloudBackupError("Project list does not match the backup manifest.")
    if len(projects) > MAX_PROJECTS:
        raise CloudBackupError("Project count exceeds the restore safety limit.")

    assets = []
    for path, data in payloads.items():
        if path.startswith("assets/"):
            parts = PurePosixPath(path).parts
            if len(parts) != 3:
                raise CloudBackupError("Backup contains an invalid media path.")
            try:
                project_id = str(uuid.UUID(parts[1]))
            except ValueError:
                raise CloudBackupError("Backup contains an invalid media project ID.") from None
            filename = parts[2]
            if not storage.ASSET_NAME.fullmatch(filename):
                raise CloudBackupError("Backup contains an invalid media filename.")
            assets.append((project_id, filename, data))

    expected_assets = set()
    for project in projects:
        expected_assets.update(_project_asset_refs(project))
    archived_assets = {(pid, filename) for pid, filename, _ in assets}
    if expected_assets != archived_assets:
        raise CloudBackupError("Media files do not match the project asset references.")

    # Refuse to overwrite existing user data. Restore only into an empty target.
    for project in projects:
        if persistence.project_id_exists(str(project["id"])):
            raise CloudBackupError("Restore target already contains one or more matching project IDs.")

    uploaded, saved = [], []
    try:
        for project_id, filename, data in assets:
            ext = filename.rsplit(".", 1)[-1]
            content_type = {
                "jpg": "image/jpeg", "png": "image/png", "webp": "image/webp",
                "mp4": "video/mp4", "mov": "video/quicktime", "webm": "video/webm",
                "mkv": "video/x-matroska", "mp3": "audio/mpeg", "wav": "audio/wav",
                "ogg": "audio/ogg", "flac": "audio/flac", "m4a": "audio/mp4", "aac": "audio/aac",
            }[ext]
            storage.upload_object(project_id, filename, data, content_type)
            uploaded.append((project_id, filename))
        for project in projects:
            persistence.save_project(project)
            saved.append(str(project["id"]))
    except (persistence.PersistenceError, storage.StorageError, OSError) as exc:
        for project_id in saved:
            try:
                persistence.delete_project(project_id)
            except persistence.PersistenceError:
                pass
        for project_id, filename in uploaded:
            try:
                storage.delete_object(project_id, filename)
            except storage.StorageError:
                pass
        raise CloudBackupError("Restore failed; newly created rows and objects were rolled back where possible.") from None

    return {"status": "restored", "projects": len(saved), "media_files": len(uploaded)}
