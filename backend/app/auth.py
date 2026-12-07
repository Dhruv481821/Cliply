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

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DB_PATH = DATA_DIR / "clipforge.db"

JWT_SECRET = os.getenv("JWT_SECRET", "pulseclip-dev-secret-change-in-prod")
JWT_ALGORITHM = "HS256"
FREE_SIGNUP_CREDITS = 2
VALID_ROLES = {"user", "admin", "head_admin"}

security = HTTPBearer(auto_error=False)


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
        # Promote first existing user to head_admin if none exists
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


def _public_user(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "credits": row["credits"],
        "plan": row["plan"],
        "role": row["role"] if "role" in row.keys() else "user",
        "created_at": row["created_at"],
    }


def _determine_initial_role(conn: sqlite3.Connection, email: str) -> str:
    head_email = os.getenv("HEAD_ADMIN_EMAIL", "").strip().lower()
    if head_email and email == head_email:
        return "head_admin"
    count = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()["cnt"]
    return "head_admin" if count == 0 else "user"


def signup_user(name: str, email: str, password: str) -> dict[str, Any]:
    clean_email = email.strip().lower()
    if not clean_email or "@" not in clean_email:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if len(password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters.")

    with _get_conn() as conn:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (clean_email,)).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="An account with this email already exists.")

        role = _determine_initial_role(conn, clean_email)
        now = datetime.now(timezone.utc).isoformat()
        cur = conn.execute(
            "INSERT INTO users (name, email, password_hash, credits, plan, role, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (name.strip() or "Creator", clean_email, _hash_password(password), FREE_SIGNUP_CREDITS, "free", role, now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()

    return {"token": _create_token(row["id"], row["email"]), "user": _public_user(row)}


def login_user(email: str, password: str) -> dict[str, Any]:
    clean_email = email.strip().lower()
    with _get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (clean_email,)).fetchone()
    if not row or not _verify_password(password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    return {"token": _create_token(row["id"], row["email"]), "user": _public_user(row)}


def oauth_sync_user(name: str, email: str) -> dict[str, Any]:
    """Create or fetch a user authenticated via Supabase Google OAuth."""
    clean_email = email.strip().lower()
    if not clean_email or "@" not in clean_email:
        raise HTTPException(status_code=400, detail="Valid email required from Google OAuth.")

    with _get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (clean_email,)).fetchone()
        if not row:
            role = _determine_initial_role(conn, clean_email)
            now = datetime.now(timezone.utc).isoformat()
            random_pw = secrets.token_urlsafe(24)
            cur = conn.execute(
                "INSERT INTO users (name, email, password_hash, credits, plan, role, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (name.strip() or clean_email.split("@")[0], clean_email, _hash_password(random_pw), FREE_SIGNUP_CREDITS, "free", role, now),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()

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

    with _get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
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
    with _get_conn() as conn:
        row = conn.execute("SELECT credits FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="User not found.")
        if row["credits"] <= 0:
            raise HTTPException(
                status_code=402,
                detail="0 credits remaining! Upgrade to Creator Plan to generate more packs & clips.",
            )
        conn.execute("UPDATE users SET credits = credits - 1 WHERE id = ?", (user_id,))
        conn.commit()
        updated = conn.execute("SELECT credits FROM users WHERE id = ?", (user_id,)).fetchone()
        return int(updated["credits"])


def upgrade_user_plan(user_id: int, plan: str = "creator", bonus_credits: int = 25) -> dict[str, Any]:
    with _get_conn() as conn:
        conn.execute(
            "UPDATE users SET plan = ?, credits = credits + ? WHERE id = ?",
            (plan, bonus_credits, user_id),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return _public_user(row)


def list_all_users() -> list[dict[str, Any]]:
    with _get_conn() as conn:
        rows = conn.execute("SELECT * FROM users ORDER BY id ASC").fetchall()
    return [_public_user(r) for r in rows]


def set_user_role(actor_id: int, target_user_id: int, new_role: str) -> dict[str, Any]:
    if new_role not in ("user", "admin"):
        raise HTTPException(status_code=400, detail="Role must be 'user' or 'admin'.")
    if actor_id == target_user_id:
        raise HTTPException(status_code=400, detail="Head Admin cannot demote themselves.")

    with _get_conn() as conn:
        target = conn.execute("SELECT * FROM users WHERE id = ?", (target_user_id,)).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="Target user not found.")
        if target["role"] == "head_admin":
            raise HTTPException(status_code=400, detail="Cannot change another Head Admin's role.")
        conn.execute("UPDATE users SET role = ? WHERE id = ?", (new_role, target_user_id))
        conn.commit()
        updated = conn.execute("SELECT * FROM users WHERE id = ?", (target_user_id,)).fetchone()
    return _public_user(updated)


def admin_add_credits(target_user_id: int, credits_to_add: int) -> dict[str, Any]:
    with _get_conn() as conn:
        target = conn.execute("SELECT * FROM users WHERE id = ?", (target_user_id,)).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="Target user not found.")
        conn.execute(
            "UPDATE users SET credits = MAX(0, credits + ?) WHERE id = ?",
            (credits_to_add, target_user_id),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM users WHERE id = ?", (target_user_id,)).fetchone()
    return _public_user(updated)
