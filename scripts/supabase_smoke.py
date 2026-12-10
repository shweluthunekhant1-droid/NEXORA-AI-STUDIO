"""Live, cleanup-safe smoke test for NEXORA's optional Supabase adapters.

Run from the repository root after setting server-only environment variables:
    NEXORA_STORAGE_BACKEND=supabase python -m scripts.supabase_smoke

The script creates one uniquely named test project and one tiny private object,
verifies create/read/update/list and upload/download, then attempts to delete both.
It never prints credentials or response bodies.
"""
import os
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app import persistence, storage


def _delete_test_object(project_id: str, filename: str) -> None:
    base, key, bucket = storage._config()
    request = Request(
        storage._object_url(base, bucket, project_id, filename),
        headers={
            "apikey": key,
            **({"Authorization": "Bearer " + key} if not key.startswith("sb_secret_") else {}),
        },
        method="DELETE",
    )
    try:
        with urlopen(request, timeout=30) as response:
            response.read()
    except HTTPError as exc:
        if exc.code != 404:
            raise RuntimeError(f"Storage cleanup failed (HTTP {exc.code}).") from None
    except (URLError, TimeoutError, OSError):
        raise RuntimeError("Storage cleanup could not reach Supabase.") from None


def _delete_test_project(project_id: str) -> None:
    persistence._request(
        "DELETE",
        "nexora_projects",
        query={"id": f"eq.{project_id}"},
    )


def main() -> int:
    if os.environ.get("NEXORA_STORAGE_BACKEND", "").strip().lower() != "supabase":
        raise SystemExit("Set NEXORA_STORAGE_BACKEND=supabase before running this smoke test.")
    # Validate required server-only configuration before creating anything.
    persistence._config()
    project_id = str(uuid.uuid4())
    filename = uuid.uuid4().hex + ".jpg"
    marker = "NEXORA-SUPABASE-SMOKE-" + uuid.uuid4().hex
    project = {
        "id": project_id,
        "title": "NEXORA Supabase connection smoke test",
        "idea": marker,
        "language": "en",
        "status": "smoke_test",
        "scenes": [],
    }
    payload = b"NEXORA private storage smoke test; not a real image."
    project_created = False
    object_uploaded = False
    failed = False

    try:
        persistence.save_project(project)
        project_created = True
        fetched = persistence.get_project(project_id)
        assert fetched and fetched.get("idea") == marker
        print("PASS: project create/read")

        project["status"] = "smoke_test_updated"
        persistence.save_project(project)
        updated = persistence.get_project(project_id)
        assert updated and updated.get("status") == "smoke_test_updated"
        print("PASS: project update/read")

        listed = persistence.list_projects()
        assert any(item.get("id") == project_id for item in listed)
        print("PASS: project list")

        storage.upload_object(project_id, filename, payload, "image/jpeg")
        object_uploaded = True
        downloaded = storage.download_object(project_id, filename)
        assert downloaded == payload
        print("PASS: private Storage upload/download")
    except Exception as exc:
        failed = True
        print(f"FAIL: {type(exc).__name__}: {exc}")
    finally:
        if object_uploaded:
            try:
                _delete_test_object(project_id, filename)
                print("CLEANUP: private test object removed")
            except Exception as exc:
                failed = True
                print(f"CLEANUP WARNING: private test object remains ({type(exc).__name__})")
        if project_created:
            try:
                _delete_test_project(project_id)
                print("CLEANUP: test project row removed")
            except Exception as exc:
                failed = True
                print(f"CLEANUP WARNING: test project row remains ({type(exc).__name__})")

    if failed:
        return 1
    print("SUPABASE LIVE SMOKE TEST: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
