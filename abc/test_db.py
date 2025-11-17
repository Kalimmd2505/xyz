# test_db.py
from utils.db_config import DB_CONFIG
import mysql.connector
from mysql.connector import errorcode

CREATE_USERS_SQL = """
CREATE TABLE IF NOT EXISTS users (
    email VARCHAR(255) PRIMARY KEY,
    password_hash VARBINARY(255) NOT NULL,
    name VARCHAR(255) DEFAULT NULL,
    role VARCHAR(50) DEFAULT 'Creator',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
"""

def test_conn():
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cur = conn.cursor()
        cur.execute("SELECT DATABASE()")
        print("Connected to database:", cur.fetchone())
        cur.execute(CREATE_USERS_SQL)
        print("Ensured users table exists.")
    except mysql.connector.Error as e:
        print("MySQL error:", e)
    finally:
        try:
            cur.close()
            conn.close()
        except Exception:
            pass

if __name__ == "__main__":
    test_conn()
