# utils/social_service.py
"""
MySQL-backed social account service.
"""
from typing import List, Dict, Tuple, Any
import mysql.connector
from mysql.connector import errorcode
from utils.db_config import DB_CONFIG

CREATE_SOCIAL_SQL = """
CREATE TABLE IF NOT EXISTS social_accounts (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_email VARCHAR(255) NOT NULL,
    platform VARCHAR(50) NOT NULL,
    account_id VARCHAR(255) NOT NULL,
    display_name VARCHAR(255),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY user_account_unique (user_email, platform, account_id),
    FOREIGN KEY (user_email) REFERENCES users(email) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
"""

def get_conn():
    return mysql.connector.connect(**DB_CONFIG)

def ensure_schema():
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(CREATE_SOCIAL_SQL)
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
except Exception:
    pass

# --- New Utility Functions (US-206 & US-207) ---

def simulate_oauth_flow(platform: str, account_id: str) -> tuple:
    """
    Simulate an OAuth provider response for US-206.
    """
    if not account_id or len(account_id.strip()) == 0:
        return False, "invalid_request", "Missing account identifier."
    aid = account_id.strip().lower()
    if "fail" in aid:
        return False, "oauth_rejected", "OAuth provider rejected the authorization request."
    if len(aid) < 3:
        return False, "invalid_account", "Account identifier is invalid or too short."
    # success path
    return True, "ok", "OAuth handshake succeeded (mock)."

def check_platform_permissions(user_role: str, platform: str) -> tuple:
    """
    US-207: Simulate platform-permission checks based on role.
    """
    if not user_role:
        return False, "User role unknown."
    role = user_role.strip()
    allowed_roles = ["Admin", "Creator"]
    if role in allowed_roles:
        return True, "Permission granted"
    return False, f"Role '{role}' does not have permission to connect accounts on {platform}."

# --- Existing Database Functions ---

def connect_social_account(user_email: str, platform: str, account_id: str, display_name: str = "") -> Tuple[bool, str]:
    if not user_email:
        return False, "Not authenticated."
    if not platform or not account_id:
        return False, "Platform and Account ID are required."

    conn = get_conn()
    cur = conn.cursor()
    try:
        # ensure user exists
        cur.execute("SELECT email FROM users WHERE email=%s", (user_email,))
        if not cur.fetchone():
            return False, "User not found."

        try:
            cur.execute(
                "INSERT INTO social_accounts (user_email, platform, account_id, display_name) VALUES (%s,%s,%s,%s)",
                (user_email, platform, account_id, display_name or None)
            )
            conn.commit()
            return True, "Account connected successfully."
        except mysql.connector.IntegrityError:
            return False, "This account is already connected."
        except mysql.connector.Error as e:
            return False, f"MySQL error: {e}"
    finally:
        try:
            cur.close()
            conn.close()
        except Exception:
            pass

def disconnect_social_account(user_email: str, account_id: str) -> Tuple[bool, str]:
    if not user_email:
        return False, "Not authenticated."
    if not account_id:
        return False, "Account ID required."

    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM social_accounts WHERE user_email=%s AND account_id=%s", (user_email, account_id))
        deleted = cur.rowcount
        conn.commit()
        if deleted:
            return True, "Account disconnected."
        return False, "Account not found."
    except mysql.connector.Error as e:
        return False, f"MySQL error: {e}"
    finally:
        try:
            cur.close()
            conn.close()
        except Exception:
            pass

def get_connected_accounts(user_email: str) -> List[Dict[str, Any]]:
    if not user_email:
        return []
    conn = get_conn()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute("SELECT platform, account_id, display_name, created_at FROM social_accounts WHERE user_email=%s ORDER BY created_at DESC", (user_email,))
        rows = cur.fetchall()
        return rows
    except mysql.connector.Error:
        return []
    finally:
        try:
            cur.close()
            conn.close()
        except Exception:
            pass

def link_multi_accounts(user_email: str, platform: str, account_entries: List[Dict[str, str]]) -> Tuple[bool, Dict[str, Any]]:
    if not user_email:
        return False, {"error": "Not authenticated."}
    if not platform:
        return False, {"error": "Platform is required."}

    connected = []
    skipped = []
    conn = get_conn()
    cur = conn.cursor()
    try:
        # ensure user exists
        cur.execute("SELECT email FROM users WHERE email=%s", (user_email,))
        if not cur.fetchone():
            return False, {"error": "User not found."}
        for entry in account_entries:
            aid = entry.get("account_id")
            dname = entry.get("display_name", "") or None
            if not aid:
                skipped.append({"id": None, "reason": "No account_id provided."})
                continue
            try:
                cur.execute(
                    "INSERT INTO social_accounts (user_email, platform, account_id, display_name) VALUES (%s,%s,%s,%s)",
                    (user_email, platform, aid, dname)
                )
                connected.append(aid)
            except mysql.connector.IntegrityError:
                skipped.append({"id": aid, "reason": "Already connected."})
            except mysql.connector.Error as e:
                skipped.append({"id": aid, "reason": f"MySQL error: {e}"})
        conn.commit()
        return True, {"connected": connected, "skipped": skipped}
    finally:
        try:
            cur.close()
            conn.close()
        except Exception:
            pass