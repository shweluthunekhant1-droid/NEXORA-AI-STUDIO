"""Run hosted NEXORA cloud checks from Termux without exposing secrets."""
import getpass
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

# Keep this aligned with the currently configured Render preview service.
# Override only when intentionally testing a separately reviewed deployment.
BASE_URL = os.environ.get(
    "NEXORA_BASE_URL", "https://nexora-provider-readiness-preview.onrender.com"
).rstrip("/")
BACKUP_MAGIC = b"NEXORA-CLOUD-BACKUP-V1\n"


def request(path, token=None, method="GET", payload=None, timeout=120):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(BASE_URL + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read(2048).decode("utf-8", "replace")
        raise RuntimeError(f"{path}: HTTP {exc.code}: {detail}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"{path}: connection failed ({type(exc).__name__})") from None


def main():
    print(f"Target service: {BASE_URL}")
    print("[1/4] Checking hosted cloud readiness before requesting credentials...")
    _, _, body = request("/health")
    health = json.loads(body.decode("utf-8"))
    print(json.dumps(health, indent=2))
    expected = (
        health.get("status") == "ok"
        and health.get("project_storage") == "supabase"
        and health.get("cloud_database") == "connected"
        and health.get("private_media_bucket") == "connected"
    )
    if not expected:
        raise RuntimeError(
            "Cloud storage is not enabled and healthy. No credentials were requested "
            "and no write tests were attempted. Configure the server-side Supabase "
            "secret and storage mode in the host dashboard, then redeploy."
        )

    token = os.environ.get("NEXORA_API_TOKEN") or getpass.getpass("NEXORA owner token (hidden): ")
    if len(token) < 32:
        raise RuntimeError("The owner token must contain at least 32 characters.")

    print("[2/4] Checking provider readiness (no generation requests are sent)...")
    _, _, body = request("/providers", token=token)
    providers = json.loads(body.decode("utf-8"))
    print(json.dumps(providers, indent=2))

    print("[3/4] Running temporary project/media round-trip...")
    _, _, body = request("/admin/storage-smoke", token=token, method="POST", payload={})
    smoke = json.loads(body.decode("utf-8"))
    print(json.dumps(smoke, indent=2))
    if smoke.get("status") != "passed" or not all(smoke.get("checks", {}).values()):
        raise RuntimeError("Cloud storage smoke test failed; inspect cleanup status before retrying.")

    print("[4/4] Downloading encrypted cloud backup...")
    passphrase = os.environ.get("NEXORA_BACKUP_PASSPHRASE") or getpass.getpass("Backup passphrase, 12+ chars (hidden): ")
    if len(passphrase) < 12:
        raise RuntimeError("Backup passphrase must contain at least 12 characters.")
    _, _, body = request("/admin/cloud-backup", token=token, method="POST", payload={"passphrase": passphrase})
    if not body.startswith(BACKUP_MAGIC):
        raise RuntimeError("Backup response did not contain the expected encrypted NEXORA format.")
    if len(body) > 256 * 1024 * 1024:
        raise RuntimeError("Backup is larger than the supported 256 MiB limit.")

    downloads = Path.home() / "storage" / "downloads"
    if not downloads.is_dir():
        downloads = Path.home() / "NEXORA-backups"
        downloads.mkdir(parents=True, exist_ok=True)
        print("Android Downloads folder not available; saving under ~/NEXORA-backups.")
    filename = "NEXORA-cloud-backup-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".nxb"
    target = downloads / filename
    old_umask = os.umask(0o077)
    try:
        target.write_bytes(body)
        target.chmod(0o600)
    finally:
        os.umask(old_umask)
    print(f"Encrypted backup saved: {target}")
    print(f"Backup size: {len(body)} bytes")
    print("PASS: health, provider status read, cloud round-trip, encrypted backup download.")
    print("NOTE: This does not test restore against a separate empty Supabase project.")
    print("Keep the passphrase safe. Losing it makes the encrypted backup unrecoverable.")

if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, json.JSONDecodeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
