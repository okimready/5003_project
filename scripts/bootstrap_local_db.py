"""One-time setup of the private MySQL instance after initialize-insecure.

Generates random root and application passwords. Secrets stay in ignored local files.
"""
import secrets
from pathlib import Path

import pymysql
from pymysql.constants import CLIENT


ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".local_mysql"


def run_sql(cur, path):
    cur.execute(path.read_text(encoding="utf-8"))
    while cur.nextset():
        pass


def main():
    admin_file = LOCAL / "admin_password.txt"
    if admin_file.exists():
        raise SystemExit("Private database is already configured.")
    db = pymysql.connect(host="127.0.0.1", port=3307, user="root", password="",
                         autocommit=True, client_flag=CLIENT.MULTI_STATEMENTS)
    app_password = secrets.token_urlsafe(36)
    admin_password = secrets.token_urlsafe(48)
    try:
        with db.cursor() as cur:
            run_sql(cur, ROOT / "database" / "schema.sql")
            run_sql(cur, ROOT / "database" / "seed.sql")
            cur.execute("CREATE USER IF NOT EXISTS 'campusconnect'@'localhost' IDENTIFIED BY %s", (app_password,))
            cur.execute("CREATE USER IF NOT EXISTS 'campusconnect'@'127.0.0.1' IDENTIFIED BY %s", (app_password,))
            cur.execute("GRANT SELECT,INSERT,UPDATE,DELETE,SHOW VIEW ON campusconnect.* TO 'campusconnect'@'localhost'")
            cur.execute("GRANT SELECT,INSERT,UPDATE,DELETE,SHOW VIEW ON campusconnect.* TO 'campusconnect'@'127.0.0.1'")
            env_path = ROOT / ".env"
            existing = env_path.read_text(encoding="utf-8") if env_path.exists() else ""
            settings = dict(line.split("=", 1) for line in existing.splitlines() if "=" in line)
            settings.update({"DB_HOST": "127.0.0.1", "DB_PORT": "3307", "DB_USER": "campusconnect",
                             "DB_PASSWORD": app_password, "DB_NAME": "campusconnect"})
            settings.setdefault("SECRET_KEY", secrets.token_urlsafe(48))
            env_path.write_text("\n".join(f"{key}={value}" for key, value in settings.items()) + "\n", encoding="utf-8")
            admin_file.write_text(admin_password + "\n", encoding="utf-8")
            cur.execute("ALTER USER 'root'@'localhost' IDENTIFIED BY %s", (admin_password,))
    finally:
        db.close()
    print("Private database initialized and .env configured for port 3307.")
    print("Root password saved locally in .local_mysql/admin_password.txt; do not publish it.")


if __name__ == "__main__":
    main()
