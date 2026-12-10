"""Create, verify, and safely restore NEXORA data-directory backups.

Usage:
  python scripts/backup_restore.py backup /data /backups/nexora.tar.gz
  python scripts/backup_restore.py verify /backups/nexora.tar.gz
  python scripts/backup_restore.py restore /backups/nexora.tar.gz /restore/nexora-data
"""
import argparse
import hashlib
import io
import json
import shutil
import tarfile
import tempfile
from pathlib import Path, PurePosixPath


MANIFEST_NAME = "manifest.json"
FORMAT_VERSION = 1


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_backup(source: Path, archive: Path) -> dict:
    source = source.expanduser().resolve()
    archive = archive.expanduser().resolve()
    if not source.is_dir():
        raise ValueError(f"Source data directory does not exist: {source}")
    if archive == source or source in archive.parents:
        raise ValueError("Backup archive must be outside the source data directory")
    files = []
    for path in sorted(source.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Symlinks are not supported in backups: {path}")
        if path.is_file():
            files.append({
                "path": path.relative_to(source).as_posix(),
                "size": path.stat().st_size,
                "sha256": _sha256(path),
            })
    manifest = {"format_version": FORMAT_VERSION, "files": files}
    archive.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "w:gz") as bundle:
        manifest_bytes = _json_bytes(manifest)
        bundle.addfile(_manifest_info(len(manifest_bytes)), io.BytesIO(manifest_bytes))
        for item in files:
            path = source / item["path"]
            bundle.add(path, arcname=f"data/{item['path']}", recursive=False)
    return {"archive": str(archive), "file_count": len(files), "manifest": manifest}


def _json_bytes(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _manifest_info(size: int):
    info = tarfile.TarInfo(MANIFEST_NAME)
    info.size = size
    info.mode = 0o600
    return info


def _read_and_validate(archive: Path):
    with tarfile.open(archive, "r:gz") as bundle:
        members = bundle.getmembers()
        by_name = {member.name: member for member in members}
        if len(by_name) != len(members) or MANIFEST_NAME not in by_name:
            raise ValueError("Backup has duplicate paths or no manifest")
        manifest_member = by_name[MANIFEST_NAME]
        if not manifest_member.isfile():
            raise ValueError("Backup manifest is not a regular file")
        stream = bundle.extractfile(manifest_member)
        if stream is None:
            raise ValueError("Backup manifest cannot be read")
        manifest = json.load(stream)
        if manifest.get("format_version") != FORMAT_VERSION or not isinstance(manifest.get("files"), list):
            raise ValueError("Unsupported backup manifest")
        expected = {MANIFEST_NAME}
        for item in manifest["files"]:
            relative = PurePosixPath(item.get("path", ""))
            if relative.is_absolute() or not relative.parts or any(part in {"", ".", ".."} for part in relative.parts):
                raise ValueError("Unsafe path in backup manifest")
            name = f"data/{relative.as_posix()}"
            expected.add(name)
            member = by_name.get(name)
            if member is None or not member.isfile():
                raise ValueError(f"Missing or unsafe backup entry: {name}")
            if member.size != int(item["size"]):
                raise ValueError(f"Size mismatch: {name}")
        if set(by_name) != expected:
            raise ValueError("Backup contains unlisted or unexpected entries")
        return manifest


def verify_backup(archive: Path) -> dict:
    archive = archive.expanduser().resolve()
    manifest = _read_and_validate(archive)
    with tarfile.open(archive, "r:gz") as bundle:
        for item in manifest["files"]:
            stream = bundle.extractfile(f"data/{item['path']}")
            if stream is None:
                raise ValueError(f"Cannot read backup entry: {item['path']}")
            digest = hashlib.sha256()
            size = 0
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                size += len(chunk)
                digest.update(chunk)
            if size != item["size"] or digest.hexdigest() != item["sha256"]:
                raise ValueError(f"Checksum mismatch: {item['path']}")
    return {"status": "verified", "file_count": len(manifest["files"])}


def restore_backup(archive: Path, destination: Path) -> dict:
    archive = archive.expanduser().resolve()
    destination = destination.expanduser().resolve()
    verified = verify_backup(archive)
    if destination.exists() and (not destination.is_dir() or any(destination.iterdir())):
        raise ValueError("Restore destination must not exist or must be an empty directory")
    destination.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".nexora-restore-", dir=destination.parent))
    try:
        with tarfile.open(archive, "r:gz") as bundle:
            manifest = _read_and_validate(archive)
            for item in manifest["files"]:
                relative = PurePosixPath(item["path"])
                target = stage.joinpath(*relative.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                source = bundle.extractfile(f"data/{relative.as_posix()}")
                if source is None:
                    raise ValueError(f"Cannot read backup entry: {relative}")
                with source, target.open("wb") as output:
                    shutil.copyfileobj(source, output)
                target.chmod(0o600)
        if destination.exists():
            destination.rmdir()
        stage.rename(destination)
    except Exception:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    return {**verified, "status": "restored", "destination": str(destination)}


def main():
    parser = argparse.ArgumentParser(description="NEXORA data backup and restore utility")
    sub = parser.add_subparsers(dest="command", required=True)
    backup = sub.add_parser("backup")
    backup.add_argument("source", type=Path)
    backup.add_argument("archive", type=Path)
    verify = sub.add_parser("verify")
    verify.add_argument("archive", type=Path)
    restore = sub.add_parser("restore")
    restore.add_argument("archive", type=Path)
    restore.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.command == "backup":
        result = create_backup(args.source, args.archive)
        print(json.dumps({"status": "created", "archive": result["archive"], "file_count": result["file_count"]}))
    elif args.command == "verify":
        print(json.dumps(verify_backup(args.archive)))
    else:
        print(json.dumps(restore_backup(args.archive, args.destination)))


if __name__ == "__main__":
    main()
