# utils/api_mock.py
"""
MySQL-backed user API.
Handles: register_user, login_user, reset_password, logout_user,
update_profile, update_user_role, get_all_users.
"""
from typing import Optional, Tuple, Dict, Any
import mysql.connector
from mysql.connector import errorcode
from utils.db_config import DB_CONFIG
import bcrypt
import time

VALID_ROLES = ["Admin", "Creator", "Analyst", "Client"]

CREATE_USERS_SQL = """
CREATE TABLE IF NOT EXISTS users (
    email VARCHAR(255) PRIMARY KEY,
    password_hash VARBINARY(255) NOT NULL,
    name VARCHAR(255) DEFAULT NULL,
    role VARCHAR(50) DEFAULT 'Creator',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
"""

def get_conn():
    """Return a new MySQL connection using DB_CONFIG."""
    return mysql.connector.connect(**DB_CONFIG)

def ensure_schema():
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(CREATE_USERS_SQL)
        conn.commit()
    finally:
        try:
            cur.close()
            conn.close()
        except Exception:
            pass

# ensure table exists on import
try:
    ensure_schema()
except Exception as e:
    # Let the import fail loudly so user can debug DB issues
    raise

# Password helpers
def _hash_password(password: str) -> bytes:
    if isinstance(password, str):
        password = password.encode("utf-8")
    return bcrypt.hashpw(password, bcrypt.gensalt())

def _normalize_hash(password_hash: Any) -> Optional[bytes]:
    """
    Normalize value returned by MySQL into bytes suitable for bcrypt.
    """
    if password_hash is None:
        return None
    if isinstance(password_hash, memoryview):
        return password_hash.tobytes()
    if isinstance(password_hash, (bytes, bytearray)):
        return bytes(password_hash)
    try:
        return bytes(password_hash)
    except Exception:
        pass
    if isinstance(password_hash, str):
        try:
            return password_hash.encode("utf-8")
        except Exception:
            return password_hash.encode("utf-8", errors="ignore")
    return None

def _check_password(password: str, password_hash: Any) -> bool:
    """
    Return True if plaintext password matches stored hash.
    """
    try:
        if isinstance(password, str):
            password = password.encode("utf-8")
        ph = _normalize_hash(password_hash)
        if not ph:
            return False
        return bcrypt.checkpw(password, ph)
    except Exception:
        return False

# Seed default users if none exist
def _ensure_default_users():
    conn = get_conn()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("SELECT COUNT(*) as cnt FROM users")
        row = cur.fetchone()
        if row and row.get("cnt", 0) == 0:
            cur.execute(
                "INSERT INTO users (email, password_hash, name, role) VALUES (%s, %s, %s, %s)",
                ("admin@smms.com", _hash_password("adminpassword"), "System Admin", "Admin")
            )
            cur.execute(
                "INSERT INTO users (email, password_hash, name, role) VALUES (%s, %s, %s, %s)",
                ("creator@smms.com", _hash_password("testpassword"), "Jane Creator", "Creator")
            )
            conn.commit()
    finally:
        try:
            cur.close()
            conn.close()
        except Exception:
            pass

try:
    _ensure_default_users()
except Exception:
    pass

# --- NEW MOCK FUNCTION FOR CONTENT STABILITY ---

def get_draft(user_email: str, draft_id: str) -> Optional[Dict[str, Any]]:
    """
    MOCK/Placeholder: Provides basic data structure for a draft.
    (In a real scenario, this would likely be implemented in post_service,
    but this placeholder ensures older code paths don't crash.)
    """
    # This mock structure satisfies the draft check in the schedule route.
    return {
        "id": draft_id,
        "title": "Mock Draft Title",
        "content": "Mock content for pre-fill.",
        "platforms": ["Facebook", "Twitter"]
    }

# --- API functions ---
def register_user(email: str, password: str, name: str = "New User", role: str = "Creator") -> Tuple[bool, str]:
    if role not in VALID_ROLES:
        role = "Creator"
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT email FROM users WHERE email=%s", (email,))
        if cur.fetchone():
            return False, "User already exists."
        pw_hash = _hash_password(password)
        cur.execute(
            "INSERT INTO users (email, password_hash, name, role) VALUES (%s, %s, %s, %s)",
            (email, pw_hash, name, role)
        )
        conn.commit()
        return True, "Registration successful!"
    except mysql.connector.Error as e:
        return False, f"MySQL error: {str(e)}"
    finally:
        try:
            cur.close()
            conn.close()
        except Exception:
            pass

def login_user(email: str, password: str) -> Tuple[bool, str, Optional[str], Optional[str]]:
    conn = get_conn()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("SELECT email, password_hash, role, name FROM users WHERE email=%s", (email,))
        row = cur.fetchone()
        if not row:
            return False, "User not found.", None, None
        stored = row.get("password_hash")
        if not _check_password(password, stored):
            return False, "Incorrect password.", None, None
        return True, "Login successful!", row.get("role", "Creator"), row.get("name", "User")
    finally:
        try:
            cur.close()
            conn.close()
        except Exception:
            pass

def reset_password(email: str, new_password: str) -> Tuple[bool, str]:
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT email FROM users WHERE email=%s", (email,))
        if not cur.fetchone():
            return False, "Email not registered."
        new_hash = _hash_password(new_password)
        cur.execute("UPDATE users SET password_hash=%s WHERE email=%s", (new_hash, email))
        conn.commit()
        return True, "Password reset successful!"
    except mysql.connector.Error as e:
        return False, f"MySQL error: {str(e)}"
    finally:
        try:
            cur.close()
            conn.close()
        except Exception:
            pass

def logout_user(email: str) -> Tuple[bool, str]:
    return True, f"User {email} logged out successfully."

def update_profile(email: str, new_name: str) -> Tuple[bool, str]:
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT email FROM users WHERE email=%s", (email,))
        if not cur.fetchone():
            return False, "User not found."
        cur.execute("UPDATE users SET name=%s WHERE email=%s", (new_name, email))
        conn.commit()
        return True, "Profile updated successfully!"
    finally:
        try:
            cur.close()
            conn.close()
        except Exception:
            pass

def update_user_role(admin_email: str, user_email: str, new_role: str) -> Tuple[bool, str]:
    if new_role not in VALID_ROLES:
        return False, f"Invalid role: {new_role}."
    conn = get_conn()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("SELECT role FROM users WHERE email=%s", (admin_email,))
        admin_row = cur.fetchone()
        if not admin_row or admin_row.get("role") != "Admin":
            return False, "Forbidden: Only Admin users can manage roles."
        cur.execute("SELECT email FROM users WHERE email=%s", (user_email,))
        if not cur.fetchone():
            return False, "Target user not found."
        cur.execute("UPDATE users SET role=%s WHERE email=%s", (new_role, user_email))
        conn.commit()
        return True, f"Role for {user_email} updated to {new_role}."
    finally:
        try:
            cur.close()
            conn.close()
        except Exception:
            pass

def get_all_users():
    conn = get_conn()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("SELECT email, name, role, created_at FROM users ORDER BY created_at DESC")
        rows = cur.fetchall()
        return [{"email": r["email"], "name": r.get("name"), "role": r.get("role")} for r in rows]
    finally:
        try:
            cur.close()
            conn.close()
        except Exception:
            pass