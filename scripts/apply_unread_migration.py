"""Apply the one-time unread-message migration to the private local database."""
from pathlib import Path

import pymysql
from pymysql.constants import CLIENT

ROOT = Path(__file__).resolve().parents[1]


def main():
    password = (ROOT / ".local_mysql/admin_password.txt").read_text(encoding="utf-8").strip()
    sql = (ROOT / "database/migrations/005_message_unread.sql").read_text(encoding="utf-8")
    db = pymysql.connect(host="127.0.0.1", port=3307, user="root", password=password,
                         autocommit=True, client_flag=CLIENT.MULTI_STATEMENTS)
    try:
        with db.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema='campusconnect' "
                        "AND table_name='conversation_messages' AND column_name='read_at'")
            if cur.fetchone()[0]:
                print("Unread-message migration already applied.")
                return
            cur.execute(sql)
            while cur.nextset():
                pass
    finally:
        db.close()
    print("Unread-message migration applied; historical messages marked read.")


if __name__ == "__main__":
    main()
