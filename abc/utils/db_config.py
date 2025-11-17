# utils/db_config.py
import os
from dotenv import load_dotenv

# load .env from project root
load_dotenv()

def _get_env(name, default=None):
    val = os.getenv(name, default)
    if val is None:
        return default
    return val

DB_CONFIG = {
    "host": _get_env("SMMS_DB_HOST", "localhost"),
    "port": int(_get_env("SMMS_DB_PORT", 3306)),
    "user": _get_env("SMMS_DB_USER", "smms_user"),
    "password": _get_env("SMMS_DB_PASSWORD", ""),
    "database": _get_env("SMMS_DB_NAME", "smms_db"),
    # mysql-connector supports autocommit flag; keep it True for simple apps
    "autocommit": True,
}