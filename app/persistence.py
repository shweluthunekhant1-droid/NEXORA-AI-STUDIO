"""Server-only Supabase PostgREST adapter for NEXORA project metadata."""
import json
import os
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class PersistenceError(RuntimeError):
    """Safe persistence error without leaking credentials or response bodies."""


def backend_name():
    value = os.environ.get("NEXORA_STORAGE_BACKEND", "filesystem").strip().lower()
    if value not in {"filesystem", "supabase"}:
        raise PersistenceError("Unsupported NEXORA_STORAGE_BACKEND setting")
    return value


def supabase_enabled():
    return backend_name() == "supabase"


def _config():
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = os.environ.get("SUPABASE_SECRET_KEY", "").strip()
    if not url.startswith("https://") or not key:
        raise PersistenceError("Supabase selected but SUPABASE_URL or SUPABASE_SECRET_KEY is missing.")
    return url, key


def _request(method, table, payload=None, query=None, prefer=None):
    base, key = _config()
    suffix = "?" + urlencode(query) if query else ""
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"apikey": key, "Accept": "application/json"}
    # New sb_secret keys are opaque API keys, not JWTs; send them only as apikey.
    if not key.startswith("sb_secret_"):
        headers["Authorization"] = "Bearer " + key
    if body is not None:
        headers["Content-Type"] = "application/json"
    if prefer:
        headers["Prefer"] = prefer
    elif method == "POST":
        headers["Prefer"] = "resolution=merge-duplicates,return=minimal"
    request = Request(f"{base}/rest/v1/{table}{suffix}", data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=15) as response:
            raw = response.read()
    except HTTPError as exc:
        raise PersistenceError(f"Supabase request failed (HTTP {exc.code}); check Data API exposure and table grants.") from None
    except (URLError, TimeoutError, OSError):
        raise PersistenceError("Supabase is temporarily unreachable; cloud save did not complete.") from None
    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise PersistenceError("Supabase returned an invalid response.") from None


def health_check():
    """Verify that the configured server key can read the NEXORA database."""
    rows = _request("GET", "nexora_projects", query={
        "select": "id", "limit": "1",
    })
    if not isinstance(rows, list):
        raise PersistenceError("Supabase returned an unexpected health-check response.")
    return True


def _owner_scope():
    """Return a mandatory owner filter when Supabase Auth mode is enabled."""
    if os.environ.get("NEXORA_AUTH_MODE", "shared_token").strip().lower() == "supabase":
        from app.identity import current_user_id
        owner_id = current_user_id()
        if not owner_id:
            raise PersistenceError("Authenticated project owner is required.")
        return owner_id
    return None


def get_project(project_id):
    query = {"id": f"eq.{project_id}", "select": "project_data", "limit": "1"}
    owner_id = _owner_scope()
    if owner_id:
        query["owner_id"] = f"eq.{owner_id}"
    rows = _request("GET", "nexora_projects", query=query)
    if not rows:
        return None
    data = rows[0].get("project_data")
    if not isinstance(data, dict):
        raise PersistenceError("Stored project data has an invalid format.")
    return data


def list_projects():
    query = {"select": "project_data", "order": "updated_at.desc"}
    owner_id = _owner_scope()
    if owner_id:
        query["owner_id"] = f"eq.{owner_id}"
    rows = _request("GET", "nexora_projects", query=query)
    return [row["project_data"] for row in (rows or [])
            if isinstance(row.get("project_data"), dict)]

def project_id_exists(project_id):
    """Check global ID occupancy without returning another owner's project data.

    Used only by the administrator-only restore flow before writing shared
    object-storage paths, where an owner-scoped lookup is not sufficient.
    """
    rows = _request("GET", "nexora_projects", query={
        "id": f"eq.{project_id}", "select": "id", "limit": "1",
    })
    return bool(rows)


def save_project(project):
    project_id = str(project.get("id", ""))
    if not project_id:
        raise PersistenceError("Project ID is required for cloud persistence.")
    owner_id = _owner_scope()
    payload = {
        "id": project_id,
        "title": str(project.get("title", "Untitled"))[:100],
        "idea": str(project.get("idea", ""))[:3000],
        "language": str(project.get("language", "en"))[:35],
        "status": str(project.get("status", "draft"))[:40],
        "project_data": project,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    if owner_id:
        # Never use merge-duplicates for account-owned rows: a conflicting ID
        # belonging to another user must not be reassigned by a service-role upsert.
        payload["owner_id"] = owner_id
        project["owner_id"] = owner_id
        existing = get_project(project_id)
        if existing is not None:
            _request("PATCH", "nexora_projects", payload=payload, query={
                "id": f"eq.{project_id}", "owner_id": f"eq.{owner_id}",
            })
            if get_project(project_id) is None:
                raise PersistenceError("Project ownership changed during save; no data was updated.")
            return
        _request("POST", "nexora_projects", payload=payload,
                 query={"on_conflict": "id"},
                 prefer="resolution=ignore-duplicates,return=minimal")
        if get_project(project_id) is None:
            raise PersistenceError("Project ID is already owned by another account or could not be saved.")
        return
    _request("POST", "nexora_projects", payload=payload, query={"on_conflict": "id"})


def delete_project(project_id):
    """Delete one project row by its UUID after a verified backup or smoke test."""
    import uuid
    try:
        safe_id = str(uuid.UUID(project_id))
    except (ValueError, TypeError, AttributeError):
        raise PersistenceError("Invalid project ID for deletion.") from None
    query = {"id": f"eq.{safe_id}"}
    owner_id = _owner_scope()
    if owner_id:
        query["owner_id"] = f"eq.{owner_id}"
    _request("DELETE", "nexora_projects", query=query)
    return True
