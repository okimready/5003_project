"""Apply the images/chat migration to the existing private MySQL instance."""
from pathlib import Path

import pymysql
from pymysql.constants import CLIENT


ROOT = Path(__file__).resolve().parents[1]


def main():
    password = (ROOT / ".local_mysql" / "admin_password.txt").read_text(encoding="utf-8").strip()
    sql = (ROOT / "database" / "migrations" / "001_images_chat.sql").read_text(encoding="utf-8")
    db = pymysql.connect(host="127.0.0.1", port=3307, user="root", password=password,
                         autocommit=True, client_flag=CLIENT.MULTI_STATEMENTS)
    try:
        with db.cursor() as cur:
            cur.execute(sql)
            while cur.nextset():
                pass
    finally:
        db.close()
    print("Images and chat migration applied.")


if __name__ == "__main__":
    main()
