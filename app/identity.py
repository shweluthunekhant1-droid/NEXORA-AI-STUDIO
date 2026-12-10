"""Supabase Auth adapter for server-managed NEXORA sessions.

Only opaque user IDs leave this module. Access and refresh tokens must remain
in HttpOnly cookies and must never be logged or returned to browser JavaScript.
"""
import json
import os
from contextvars import ContextVar
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import quote


_current_user_id = ContextVar("nexora_current_user_id", default=None)


class IdentityError(RuntimeError):
    """Safe identity error that never includes provider response bodies."""


def current_user_id():
    return _current_user_id.get()


def set_current_user(user_id):
    return _current_user_id.set(user_id)


def reset_current_user(token):
    _current_user_id.reset(token)


def _config():
    base = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = (os.environ.get("SUPABASE_PUBLISHABLE_KEY")
           or os.environ.get("SUPABASE_ANON_KEY", "")).strip()
    if not base.startswith("https://") or not key:
        raise IdentityError("Supabase Auth is not configured.")
    return base, key


def _auth_request(path, payload=None, access_token=None, method=None):
    base, key = _config()
    headers = {"apikey": key, "Accept": "application/json"}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    if access_token:
        headers["Authorization"] = "Bearer " + access_token
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(base + "/auth/v1/" + path.lstrip("/"),
                      data=body, headers=headers,
                      method=method or ("POST" if payload is not None else "GET"))
    try:
        with urlopen(request, timeout=12) as response:
            raw = response.read()
    except HTTPError as exc:
        # Do not pass upstream response text to clients; it may contain PII.
        if exc.code in (400, 401, 403, 422):
            raise IdentityError("Email or password could not be accepted.") from None
        raise IdentityError("Identity provider request failed.") from None
    except (URLError, TimeoutError, OSError):
        raise IdentityError("Identity provider is temporarily unavailable.") from None
    try:
        result = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise IdentityError("Identity provider returned an invalid response.") from None
    if not isinstance(result, dict):
        raise IdentityError("Identity provider returned an invalid response.")
    return result


def sign_up(email, password):
    email = str(email).strip().lower()
    if len(email) > 254 or "@" not in email:
        raise IdentityError("Enter a valid email address.")
    if not isinstance(password, str) or len(password) < 12 or len(password) > 128:
        raise IdentityError("Password must be between 12 and 128 characters.")
    result = _auth_request("signup", {"email": email, "password": password})
    user = result.get("user") or {}
    if not user.get("id"):
        raise IdentityError("Account creation could not be completed.")
    session = result.get("access_token") and result.get("refresh_token")
    return {"user_id": str(user["id"]), "session": result if session else None}


def sign_in(email, password):
    email = str(email).strip().lower()
    if not email or not isinstance(password, str) or not password:
        raise IdentityError("Email and password are required.")
    result = _auth_request("token?grant_type=password",
                           {"email": email, "password": password})
    if not result.get("access_token") or not result.get("refresh_token"):
        raise IdentityError("Email verification may be required before signing in.")
    user = result.get("user") or {}
    if not user.get("id"):
        raise IdentityError("Identity provider returned an invalid session.")
    return {"user_id": str(user["id"]), "session": result}


def refresh_session(refresh_token):
    if not isinstance(refresh_token, str) or not refresh_token:
        raise IdentityError("Session expired. Please sign in again.")
    result = _auth_request("token?grant_type=refresh_token",
                           {"refresh_token": refresh_token})
    if not result.get("access_token") or not result.get("refresh_token"):
        raise IdentityError("Session refresh failed. Please sign in again.")
    user = result.get("user") or {}
    if not user.get("id"):
        raise IdentityError("Identity provider returned an invalid session.")
    return {"user_id": str(user["id"]), "session": result}


def validate_access_token(access_token):
    if not isinstance(access_token, str) or not access_token:
        return None
    result = _auth_request("user", access_token=access_token)
    user_id = (result.get("id") or result.get("sub"))
    return str(user_id) if user_id else None


def request_password_reset(email):
    email = str(email).strip().lower()
    if not email or len(email) > 254 or "@" not in email:
        raise IdentityError("Enter a valid email address.")
    redirect_to = os.environ.get(
        "NEXORA_AUTH_REDIRECT_URL",
        "https://nexora-ai-studio-preview-lfm4.onrender.com/studio"
    ).strip()
    if not redirect_to.startswith("https://"):
        raise IdentityError("Password recovery redirect must use HTTPS.")
    _auth_request("recover?redirect_to=" + quote(redirect_to, safe=""),
                  {"email": email})
    # Deliberately identical for existing and unknown accounts.
    return {"status": "if_account_exists_email_sent"}


def update_password(access_token, password):
    if not isinstance(password, str) or len(password) < 12 or len(password) > 128:
        raise IdentityError("Password must be between 12 and 128 characters.")
    user_id = validate_access_token(access_token)
    if not user_id:
        raise IdentityError("Recovery link is invalid or expired.")
    _auth_request("user", {"password": password}, access_token, method="PUT")
    return {"user_id": user_id}


def complete_password_recovery(access_token, refresh_token, password):
    user_id = validate_access_token(access_token)
    if not user_id:
        raise IdentityError("Recovery link is invalid or expired.")
    refreshed = refresh_session(refresh_token)
    if refreshed["user_id"] != user_id:
        raise IdentityError("Recovery session does not match the account.")
    update_password(refreshed["session"]["access_token"], password)
    return refreshed
