from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import os
from pathlib import Path
import secrets
import sqlite3
from typing import Any

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
import requests

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DB_PATH = DATA_DIR / "clipforge.db"

JWT_SECRET = os.getenv("JWT_SECRET", "pulseclip-dev-secret-change-in-prod")
JWT_ALGORITHM = "HS256"
FREE_SIGNUP_CREDITS = 2

security = HTTPBearer(auto_error=False)


def _sb_config() -> tuple[str, str] | None:
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_SERVICE_KEY", "").strip()
    if url and key:
        return url, key
    return None


def _sb_headers(key: str, prefer: str | None = None) -> dict[str, str]:
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    return headers


def _sb_request(
    method: str,
    table: str,
    params: dict[str, str] | None = None,
    json_body: Any = None,
    prefer: str | None = None,
) -> Any:
    cfg = _sb_config()
    if not cfg:
        raise RuntimeError("Supabase not configured")
    url, key = cfg
    resp = requests.request(
        method,
        f"{url}/rest/v1/{table}",
        headers=_sb_headers(key, prefer=prefer),
        params=params,
        json=json_body,
        timeout=15,
    )
    if resp.status_code >= 400:
        raise HTTPException(
            status_code=500,
            detail=f"Supabase error ({resp.status_code}): {resp.text[:200]}",
        )
    if not resp.text:
        return None
    return resp.json()


def _get_conn() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            credits INTEGER NOT NULL DEFAULT 2,
            plan TEXT NOT NULL DEFAULT 'free',
            role TEXT NOT NULL DEFAULT 'user',
            created_at TEXT NOT NULL
        )
        """
    )
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
    if "role" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user'")
        conn.execute(
            "UPDATE users SET role = 'head_admin' WHERE id = (SELECT MIN(id) FROM users)"
        )
    conn.commit()
    return conn


def _hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return f"{salt}${digest}"


def _verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, expected_digest = stored_hash.split("$", 1)
    except ValueError:
        return False
    actual_digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return hmac.compare_digest(actual_digest, expected_digest)


def _create_token(user_id: int, email: str) -> str:
    payload = {
        "sub": str(user_id),
        "email": email,
        "exp": datetime.now(timezone.utc) + timedelta(days=7),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def _public_user(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "credits": row["credits"],
        "plan": row["plan"],
        "role": row["role"] if "role" in row else "user",
        "created_at": row["created_at"],
    }


def _determine_initial_role(email: str, existing_count: int) -> str:
    head_email = os.getenv("HEAD_ADMIN_EMAIL", "").strip().lower()
    if head_email and email == head_email:
        return "head_admin"
    return "head_admin" if existing_count == 0 else "user"


def _find_user_by_email(email: str) -> dict[str, Any] | None:
    if _sb_config():
        rows = _sb_request("GET", "cliply_users", params={"email": f"eq.{email}", "limit": "1"})
        return rows[0] if rows else None
    with _get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        return dict(row) if row else None


def _find_user_by_id(user_id: int) -> dict[str, Any] | None:
    if _sb_config():
        rows = _sb_request("GET", "cliply_users", params={"id": f"eq.{user_id}", "limit": "1"})
        return rows[0] if rows else None
    with _get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def _create_user_record(name: str, email: str, password_hash: str) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    if _sb_config():
        existing_rows = _sb_request("GET", "cliply_users", params={"select": "id", "limit": "1"})
        role = _determine_initial_role(email, len(existing_rows or []))
        created = _sb_request(
            "POST",
            "cliply_users",
            json_body={
                "name": name.strip() or "Creator",
                "email": email,
                "password_hash": password_hash,
                "credits": FREE_SIGNUP_CREDITS,
                "plan": "free",
                "role": role,
                "created_at": now,
            },
            prefer="return=representation",
        )
        return created[0]

    with _get_conn() as conn:
        cnt = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()["cnt"]
        role = _determine_initial_role(email, cnt)
        cur = conn.execute(
            "INSERT INTO users (name, email, password_hash, credits, plan, role, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (name.strip() or "Creator", email, password_hash, FREE_SIGNUP_CREDITS, "free", role, now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)


def signup_user(name: str, email: str, password: str) -> dict[str, Any]:
    clean_email = email.strip().lower()
    if not clean_email or "@" not in clean_email:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if len(password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters.")

    if _find_user_by_email(clean_email):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    row = _create_user_record(name, clean_email, _hash_password(password))
    return {"token": _create_token(row["id"], row["email"]), "user": _public_user(row)}


def login_user(email: str, password: str) -> dict[str, Any]:
    clean_email = email.strip().lower()
    row = _find_user_by_email(clean_email)
    if not row or not _verify_password(password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    return {"token": _create_token(row["id"], row["email"]), "user": _public_user(row)}


def oauth_sync_user(name: str, email: str) -> dict[str, Any]:
    """Create or fetch a user authenticated via Supabase Google OAuth."""
    clean_email = email.strip().lower()
    if not clean_email or "@" not in clean_email:
        raise HTTPException(status_code=400, detail="Valid email required from Google OAuth.")

    row = _find_user_by_email(clean_email)
    if not row:
        random_pw = secrets.token_urlsafe(24)
        try:
            row = _create_user_record(name or clean_email.split("@")[0], clean_email, _hash_password(random_pw))
        except HTTPException:
            # Concurrent OAuth sync call may have just inserted the user
            row = _find_user_by_email(clean_email)
            if not row:
                raise
    return {"token": _create_token(row["id"], row["email"]), "user": _public_user(row)}


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> dict[str, Any]:
    if not credentials:
        raise HTTPException(status_code=401, detail="Please log in to continue.")
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = int(payload["sub"])
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Session expired or invalid token. Please log in again.") from exc

    row = _find_user_by_id(user_id)
    if not row:
        raise HTTPException(status_code=401, detail="User account not found.")
    return _public_user(row)


def require_admin(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if user.get("role") not in ("admin", "head_admin"):
        raise HTTPException(status_code=403, detail="Admin access required.")
    return user


def require_head_admin(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if user.get("role") != "head_admin":
        raise HTTPException(status_code=403, detail="Only Head Admin can promote or demote admins.")
    return user


def deduct_credit(user_id: int) -> int:
    row = _find_user_by_id(user_id)
    if not row:
        raise HTTPException(status_code=404, detail="User not found.")
    if row["credits"] <= 0:
        raise HTTPException(
            status_code=402,
            detail="0 credits remaining! Upgrade to Creator Plan to generate more packs & clips.",
        )
    new_credits = int(row["credits"]) - 1
    if _sb_config():
        _sb_request(
            "PATCH",
            "cliply_users",
            params={"id": f"eq.{user_id}"},
            json_body={"credits": new_credits},
        )
        return new_credits

    with _get_conn() as conn:
        conn.execute("UPDATE users SET credits = ? WHERE id = ?", (new_credits, user_id))
        conn.commit()
    return new_credits


def upgrade_user_plan(user_id: int, plan: str = "creator", bonus_credits: int = 25) -> dict[str, Any]:
    row = _find_user_by_id(user_id)
    if not row:
        raise HTTPException(status_code=404, detail="User not found.")
    new_credits = int(row["credits"]) + bonus_credits
    if _sb_config():
        updated = _sb_request(
            "PATCH",
            "cliply_users",
            params={"id": f"eq.{user_id}"},
            json_body={"plan": plan, "credits": new_credits},
            prefer="return=representation",
        )
        return _public_user(updated[0])

    with _get_conn() as conn:
        conn.execute("UPDATE users SET plan = ?, credits = ? WHERE id = ?", (plan, new_credits, user_id))
        conn.commit()
        updated_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return _public_user(dict(updated_row))


def list_all_users() -> list[dict[str, Any]]:
    if _sb_config():
        rows = _sb_request("GET", "cliply_users", params={"order": "id.asc"})
        return [_public_user(r) for r in (rows or [])]
    with _get_conn() as conn:
        rows = conn.execute("SELECT * FROM users ORDER BY id ASC").fetchall()
    return [_public_user(dict(r)) for r in rows]


def set_user_role(actor_id: int, target_user_id: int, new_role: str) -> dict[str, Any]:
    if new_role not in ("user", "admin"):
        raise HTTPException(status_code=400, detail="Role must be 'user' or 'admin'.")
    if actor_id == target_user_id:
        raise HTTPException(status_code=400, detail="Head Admin cannot demote themselves.")

    target = _find_user_by_id(target_user_id)
    if not target:
        raise HTTPException(status_code=404, detail="Target user not found.")
    if target["role"] == "head_admin":
        raise HTTPException(status_code=400, detail="Cannot change another Head Admin's role.")

    if _sb_config():
        updated = _sb_request(
            "PATCH",
            "cliply_users",
            params={"id": f"eq.{target_user_id}"},
            json_body={"role": new_role},
            prefer="return=representation",
        )
        return _public_user(updated[0])

    with _get_conn() as conn:
        conn.execute("UPDATE users SET role = ? WHERE id = ?", (new_role, target_user_id))
        conn.commit()
        updated_row = conn.execute("SELECT * FROM users WHERE id = ?", (target_user_id,)).fetchone()
    return _public_user(dict(updated_row))


def admin_add_credits(target_user_id: int, credits_to_add: int) -> dict[str, Any]:
    target = _find_user_by_id(target_user_id)
    if not target:
        raise HTTPException(status_code=404, detail="Target user not found.")
    new_credits = max(0, int(target["credits"]) + credits_to_add)

    if _sb_config():
        updated = _sb_request(
            "PATCH",
            "cliply_users",
            params={"id": f"eq.{target_user_id}"},
            json_body={"credits": new_credits},
            prefer="return=representation",
        )
        return _public_user(updated[0])

    with _get_conn() as conn:
        conn.execute("UPDATE users SET credits = ? WHERE id = ?", (new_credits, target_user_id))
        conn.commit()
        updated_row = conn.execute("SELECT * FROM users WHERE id = ?", (target_user_id,)).fetchone()
    return _public_user(dict(updated_row))
