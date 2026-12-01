"""Allow the local application user to inspect view query plans for the report."""
from pathlib import Path
import pymysql

ROOT = Path(__file__).resolve().parents[1]


def main():
    password = (ROOT / ".local_mysql/admin_password.txt").read_text(encoding="utf-8").strip()
    db = pymysql.connect(host="127.0.0.1", port=3307, user="root", password=password, autocommit=True)
    try:
        with db.cursor() as cur:
            for host in ("localhost", "127.0.0.1"):
                cur.execute(f"GRANT SHOW VIEW ON campusconnect.* TO 'campusconnect'@'{host}'")
    finally:
        db.close()
    print("Local application user can inspect view definitions and query plans.")


if __name__ == "__main__":
    main()
